"""Generation fences at all native Modbus publication paths, offline threads."""
import threading

import pytest

from primary_storage_modbus import ModbusReadError, PrimaryStorageModbusWorker
from state import ControllerState
from tests.test_v15_0_0_primary_storage_modbus import FakeClient

CFG = {"SECOND_BATTERY_MODBUS_TEMPLATE": "sma_sunny_island",
       "SECOND_BATTERY_MODBUS_HOST": "192.0.2.10",
       "SECOND_BATTERY_MODBUS_PORT": 502, "SECOND_BATTERY_MODBUS_UNIT_ID": 3,
       "SECOND_BATTERY_STALE_TIMEOUT_SECONDS": 30,
       "SECOND_BATTERY_INTEGRATION_ENABLED": True,
       "SECOND_BATTERY_SOURCE_PROFILE": "modbus_template"}


class BlockedClient(FakeClient):
    def __init__(self, *args, address, fail=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.address = address
        self.fail = fail
        self.entered = threading.Event()
        self.release = threading.Event()

    def read_registers(self, fc, address, count):
        if address == self.address:
            self.entered.set()
            assert self.release.wait(3), "test synchronization timeout"
            if self.fail:
                raise ModbusReadError("LATE_FAILURE")
        return super().read_registers(fc, address, count)


def factory_blocked(address, fail=False):
    made = []
    def factory(*args, **kwargs):
        client = BlockedClient(*args, address=address, fail=fail, **kwargs)
        made.append(client)
        return client
    return made, factory


def join(worker):
    worker._thread.join(2)
    assert not worker._thread.is_alive()


def wait_client(made):
    # The factory is executed by an actual worker thread.
    for _ in range(200):
        if made:
            break
        threading.Event().wait(.005)
    assert made and made[0].entered.wait(2)
    return made[0]


def snapshot(state):
    with state.lock:
        return tuple(getattr(state, name) for name in (
            "_primary_modbus_generation", "primary_storage_endpoint", "sma_battery_power",
            "sma_battery_soc", "last_sma_battery_update_monotonic",
            "primary_storage_last_attempt_monotonic", "primary_storage_last_success_monotonic",
            "primary_storage_source_health", "primary_storage_last_poll_ok",
            "primary_storage_last_error_code", "primary_storage_consecutive_failures",
            "primary_storage_request_count", "primary_storage_data_available",
            "primary_storage_current_discharge_floor_soc_percent",
            "primary_storage_current_discharge_floor_last_update_monotonic",
            "primary_storage_current_discharge_floor_last_error_code"))


@pytest.mark.parametrize("address,fail", [(30845, False), (30845, True), (31009, False), (31009, True)])
def test_superseded_worker_cannot_publish_or_close_new_client(address, fail):
    state = ControllerState()
    made, factory = factory_blocked(address, fail)
    old = PrimaryStorageModbusWorker(state, CFG, client_factory=factory)
    old.start()
    c = wait_client(made)
    new = None
    try:
        new = PrimaryStorageModbusWorker(state, {**CFG, "SECOND_BATTERY_MODBUS_HOST": "192.0.2.11"}, client_factory=FakeClient)
        assert state.last_sma_battery_update_monotonic is None
        assert state.primary_storage_current_discharge_floor_soc_percent is None
        new.poll_once()
        expected = snapshot(state)
        c.release.set()
        join(old)
        assert c.closed
        assert not new._client.closed
        old.refresh_health()
        old.stop(timeout_s=0)
        assert snapshot(state) == expected
        with pytest.raises(ModbusReadError, match="MODBUS_GENERATION_SUPERSEDED"):
            old.poll_once()
        with pytest.raises(RuntimeError, match="MODBUS_GENERATION_SUPERSEDED"):
            old.start()
    finally:
        c.release.set()
        old.stop()
        if new is not None:
            new.stop()


def test_stop_revokes_before_blocked_poll_returns_and_restarts_only_after_exit():
    state = ControllerState()
    made, factory = factory_blocked(31009)
    worker = PrimaryStorageModbusWorker(state, CFG, client_factory=factory)
    worker.start()
    c = wait_client(made)
    try:
        assert state.primary_storage_data_available
        gen = state._primary_modbus_generation
        worker.stop(timeout_s=0)
        assert state.sma_battery_power == -2290  # not synthetic zero
        assert not state.primary_storage_data_available
        assert state.last_sma_battery_update_monotonic is None
        assert state.sma_battery_soc is None
        expected = snapshot(state)
        with pytest.raises(RuntimeError, match="STILL_STOPPING"):
            worker.start()
        c.release.set()
        join(worker)
        assert snapshot(state) == expected
        worker._client_factory = FakeClient
        worker.start()
        worker.stop()
        assert state._primary_modbus_generation == gen + 1
        assert not state.primary_storage_data_available
    finally:
        c.release.set()
        worker.stop()


def test_stop_during_client_factory_discards_late_client_without_poll():
    state = ControllerState()
    entered, release = threading.Event(), threading.Event()
    made = []
    def factory(*args, **kwargs):
        entered.set()
        assert release.wait(3)
        client = FakeClient(*args, **kwargs)
        made.append(client)
        return client
    worker = PrimaryStorageModbusWorker(state, CFG, client_factory=factory)
    worker.start()
    try:
        assert entered.wait(2)
        worker.stop(timeout_s=0)
        expected = snapshot(state)
        release.set()
        join(worker)
        assert made[0].closed and made[0].request_count == 0
        assert snapshot(state) == expected
    finally:
        release.set()
        worker.stop()


def test_replacement_invalidates_floor_and_active_control_flags():
    state = ControllerState()
    old = PrimaryStorageModbusWorker(state, CFG, client_factory=FakeClient)
    old.poll_once()
    state.second_battery_data_valid = state.second_battery_data_used_for_control = True
    state.primary_storage_current_discharge_floor_valid = state.primary_storage_usable_soc_valid = True
    state.primary_storage_usable_soc_percent = 80
    new = PrimaryStorageModbusWorker(state, CFG, client_factory=FakeClient)
    try:
        assert not state.second_battery_data_valid and not state.second_battery_data_used_for_control
        assert not state.primary_storage_current_discharge_floor_valid and not state.primary_storage_usable_soc_valid
        assert state.primary_storage_usable_soc_percent is None
        assert state.primary_observation_age() is None and state.primary_observation_age(floor=True) is None
        assert state.sma_battery_power == -2290
        assert state.sma_battery_soc is None
        new.poll_once()
        assert state.primary_storage_data_available and state.sma_battery_soc == 85
    finally:
        old.stop()
        new.stop()
