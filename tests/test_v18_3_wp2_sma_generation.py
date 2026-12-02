# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP86: deterministic lifecycle race fixtures using real listener threads."""
import queue
import threading
from unittest.mock import patch

import pytest

from sma_energy_meter import SmaEnergyMeterClient
from tests.sma_packet_fixtures import make_packet
from tests.test_v18_3_wp2_sma_filter import setup, read, packet


class SocketFixture:
    def __init__(self, *, block_setup=False):
        self.entered_setup = threading.Event()
        self.release_setup = threading.Event()
        if not block_setup:
            self.release_setup.set()
        self.entered_receive = threading.Event()
        self.received = queue.Queue()
        self.closed = threading.Event()

    def setsockopt(self, *args):
        self.entered_setup.set()
        assert self.release_setup.wait(5)

    def bind(self, *args):
        pass

    def settimeout(self, *args):
        pass

    def recvfrom(self, *args):
        self.entered_receive.set()
        value = self.received.get(timeout=5)
        if isinstance(value, Exception):
            raise value
        return value, ('192.0.2.10', 9522)

    def close(self):
        self.closed.set()
        # Deliberately do not unblock recvfrom: a packet may already be in flight.

    def release(self):
        self.release_setup.set()
        self.received.put(OSError('synthetic stop'))


def cfg(port=9522):
    return {'GRID_METER_SOURCE': 'sma_energy_meter_udp', 'SMA_ENERGY_METER_PORT': port}


@pytest.mark.parametrize('block_setup', [False, True])
def test_old_listener_cannot_touch_new_generation(block_setup):
    c = SmaEnergyMeterClient()
    old, new = SocketFixture(block_setup=block_setup), SocketFixture()
    threads = []
    with patch('sma_energy_meter.socket.socket', side_effect=[old, new]):
        try:
            c.ensure_started(cfg())
            threads.append(c._thread)
            assert (old.entered_setup if block_setup else old.entered_receive).wait(3)
            old_generation, old_stop = c.generation, c._stop
            c.ensure_started(cfg(9523))
            threads.append(c._thread)
            assert new.entered_receive.wait(3)
            assert c.generation > old_generation and old_stop.is_set()
            assert c._stop is not old_stop and not c._stop.is_set()
            new.received.put(make_packet(import_w=400., export_w=0.))
            # Queue a signal packet through the old worker; join proves it finished.
            old.received.put(make_packet(import_w=100., export_w=0.))
            old.release_setup.set()
            threads[0].join(3)
            assert not threads[0].is_alive()
            assert old.closed.is_set() and not new.closed.is_set()
            # New worker enters recvfrom after each commit. Use a bounded wait.
            import time
            deadline = time.monotonic()+3
            while c.snapshot().packet_count == 0 and time.monotonic() < deadline:
                threading.Event().wait(.005)
            snap = c.snapshot()
            assert snap.running and snap.last_power_w == 400.
            assert snap.packet_count == snap.decode_count == 1
            assert snap.error_count == 0 and c._sock is new
        finally:
            c.stop()
            old.release(); new.release()
            for t in threads:
                t.join(3)
                assert not t.is_alive()


def test_same_key_reuses_generation_and_stop_fences_snapshot():
    c = SmaEnergyMeterClient(); sock = SocketFixture()
    with patch('sma_energy_meter.socket.socket', return_value=sock):
        c.ensure_started(cfg()); thread = c._thread
        try:
            assert sock.entered_receive.wait(3)
            generation = c.generation
            c.ensure_started(cfg())
            assert c._thread is thread and c.generation == generation
            old = c.snapshot()
            c.stop()
            assert c.generation > generation and c.snapshot().last_power_w is None
            with pytest.raises(RuntimeError, match='Empfangskontext'):
                with c.observation_guard(old):
                    pytest.fail('old context admitted')
        finally:
            c.stop(); sock.release(); thread.join(3)
            assert not thread.is_alive()


def test_current_listener_failure_invalidates_and_advances_generation():
    c = SmaEnergyMeterClient(); sock = SocketFixture()
    with patch('sma_energy_meter.socket.socket', return_value=sock):
        c.ensure_started(cfg()); thread = c._thread
        try:
            assert sock.entered_receive.wait(3)
            generation = c.generation
            sock.received.put(OSError('synthetic failure'))
            thread.join(3)
            assert not thread.is_alive()
            snap = c.snapshot()
            assert snap.generation > generation and not snap.running
            assert snap.error_count == 1 and snap.last_received_monotonic is None
            assert sock.closed.is_set() and c._sock is None
        finally:
            c.stop(); sock.release(); thread.join(3)


def test_config_switch_without_observation_invalidates_selected_grid():
    config, ctrl, s = setup()
    assert read(ctrl, config, 0)
    config['SMA_ENERGY_METER_PORT'] = 9523
    ctrl.sma_energy_meter._snapshot.last_power_w = None
    assert not read(ctrl, config, 1)
    assert s.grid_observation_age() is None and not s.grid_power_valid
    assert not s.power_history and s.observation_sample_token('grid') is None
    config['SMA_ENERGY_METER_PORT'] = 9522
    packet(ctrl, 2, 400.)
    assert read(ctrl, config, 2)
    assert list(s.power_history) == [400.]


def test_generation_switch_same_config_resets_filter():
    config, ctrl, s = setup()
    assert read(ctrl, config, 0)
    c = ctrl.sma_energy_meter
    c._generation += 1
    c._snapshot.generation = c.generation
    packet(ctrl, 1, 400.)
    assert read(ctrl, config, 1)
    assert list(s.power_history) == [400.]


def test_generation_change_between_read_and_commit_rejected():
    config, ctrl, s = setup()
    assert read(ctrl, config, 0)
    c = ctrl.sma_energy_meter
    original = c.read_grid_observation
    def late(config):
        observation = original(config)
        c.stop()
        return observation
    with patch.object(c, 'read_grid_observation', side_effect=late):
        assert not read(ctrl, config, 1)
    assert s.grid_observation_age() is None and not s.grid_power_valid
    assert not s.power_history
