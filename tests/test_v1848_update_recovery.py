# SPDX-License-Identifier: AGPL-3.0-or-later
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import hotfix_update as h


class ServiceRecovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.target = home/"opt"/"zendure-controller"
        self.target.mkdir(parents=True)
        self.record = home/".zec-deployment-state.json"
        self.tx = "20261219_094011-999999991"
        self.fd = os.open(self.target.parent,os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
        self.phases = dict(record=self.record,target=self.target,transaction_id=self.tx,
                           operation="INSTALL",package_sha256=h.RELEASE_1847,
                           source_build=h.SOURCES["18.4.6"][0],target_build=h.SOURCES["18.4.7"][0])
        self.assertTrue(h.dc.record_deployment_phase(**self.phases,phase="PREPARING")["ok"])
        self.states = {u:dict(active=i<2,autostart="disabled",pid=100+i if i<2 else 0)
                       for i,u in enumerate(h.UNITS)}
        mock = patch.object(h,"service_state",side_effect=lambda u:self.states[u].copy())
        mock.start()
        self.addCleanup(mock.stop)

    def test_remember_across_phases(self):
        h.remember_services(self.target,self.record,self.tx,self.fd,"110")
        for phase in ("PREPARED","TREE_MUTATED"):
            self.assertTrue(h.dc.record_deployment_phase(**self.phases,phase=phase)["ok"])
        old = h.dc._lifecycle_load(self.record)["services_before"]
        self.assertEqual(self.states,old)
        self.states[h.UNITS[1]]["active"]=False
        with self.assertRaises(ValueError):
            h.verify_services(old,"18.4.7")

    def test_replay_health_version_and_autostart(self):
        old = {k:v.copy() for k,v in self.states.items()}
        with patch.object(h,"local_json",return_value=dict(status="ok",schema="ZEC-MEASUREMENT-V4",version="18.4.7")) as get:
            h.verify_services(old,"18.4.7")
            get.assert_called_once_with(8090,"/health")
            with self.assertRaises(ValueError):
                h.verify_services(old,"18.4.8")
            self.states[h.UNITS[1]]["autostart"]="enabled"
            with self.assertRaises(ValueError):
                h.verify_services(old,"18.4.7")

    def test_wrong_transaction_never_promoted(self):
        before = self.record.read_bytes()
        with self.assertRaises(ValueError):
            h.inspect_interrupted(self.target,self.record,self.tx+"1",self.fd)
        self.assertEqual(before,self.record.read_bytes())

    def exercise_resume(self, broken=False):
        self.assertTrue(h.dc.record_deployment_phase(**self.phases,phase="PREPARED")["ok"])
        self.assertTrue(h.dc.record_deployment_phase(**self.phases,phase="TREE_MUTATED")["ok"])
        d = h.dc._lifecycle_load(self.record)
        path = self.record.parent/"report.json"
        d.update(install_report=str(path),backup={"size":1})
        h.dc._persist_deployment_record(self.record,d)
        for u in h.UNITS:
            self.states[u]["fragment"] = "/etc/systemd/system/"+u
        self.states[h.UNITS[1]].update(active=False,pid=0)
        def run(cmd,**kw):
            if "systemctl" in cmd:
                self.assertEqual(cmd,["sudo","systemctl","start",h.UNITS[1]])
                self.states[h.UNITS[1]].update(active=True,pid=222)
        runtime=dict(read_mode="V3_NATIVE",workspace_ready=True,control_readiness_impact="NONE")
        def get(port,url):
            if port==8090:
                return dict(status="ok",schema="ZEC-MEASUREMENT-V4",version="bad" if broken else "18.4.7")
            return dict(runtime=runtime) if url.endswith("workspace") else runtime
        with patch.object(h,"inspect_interrupted",return_value=dict(report_present=False,services_now={
                u:x.copy() for u,x in self.states.items()})), patch.object(h.subprocess,"run",side_effect=run), \
                patch.object(h.dc,"_sha256_file",return_value="a"*64), patch.object(h,"local_json",side_effect=get), \
                patch.object(h,"observe_previous",side_effect=[("READY","owner",n) for n in range(1,4)]), \
                patch.object(h.time,"sleep"):
            args=(self.target,self.record,self.tx,self.fd,"active","0")
            if broken:
                with self.assertRaises(ValueError):
                    h.resume_interrupted(*args)
                self.assertFalse(path.exists())
                self.assertEqual(h.dc._lifecycle_load(self.record)["phase"],"TREE_MUTATED")
            else:
                result=h.resume_interrupted(*args)
                self.assertEqual(result["command_effect_verification"],"NOT_EVALUABLE")
                self.assertEqual(h.dc._lifecycle_load(self.record)["phase"],"COMMITTED")
                self.assertEqual(h.json.loads(path.read_bytes()),result)

    def test_resume_replay_ok(self):
        self.exercise_resume()

    def test_resume_replay_wrong_version(self):
        self.exercise_resume(True)

    def test_interrupted_degraded_old_build_explicit_only(self):
        from tests.test_v18_3_degraded_telemetry_deployment import observations
        ready,s = observations()
        version = "18.4.7"
        build = h.SOURCES[version][0]
        ready.update(version=version,build_id=build)
        ready["instance_owner"]["build_id"]=build
        ready["checks"]["controller"]["mode"]="STOP_HOLD"
        s.update(current_mode="STOP_HOLD",controller_build_id=build,instance_owner_build_id=build,loop_counter=33)
        health = dict(status="ok",alive=True,version=version,build_id=build,instance_owner=ready["instance_owner"])
        with patch.object(h,"local_json",side_effect=lambda port,url:{"/ready":ready,"/health":health,"/status":s}[url]):
            with self.assertRaises(ValueError):
                h.observe_previous(4242,False)
            self.assertEqual(h.observe_previous(4242,True)[0],"DEGRADED_TELEMETRY")
            s["zendure_system_signed_power"]=1
            with self.assertRaises(ValueError):
                h.observe_previous(4242,True)
