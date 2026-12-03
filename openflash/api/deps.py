"""Shared application state container."""

from __future__ import annotations

from dataclasses import dataclass

from openflash.services.connection import ConnectionService
from openflash.services.horn import HornService
from openflash.services.light_discovery import LightDiscoveryService
from openflash.services.lighting import LightingService
from openflash.services.mapping_lab import MappingLabService
from openflash.services.monitor import MonitorService
from openflash.services.profiles import ProfileService
from openflash.services.recorder import RecorderService
from openflash.services.simulator import VehicleNetworkSimulator
from openflash.services.vehicle_control import VehicleControlService
from openflash.services.vehicles import VehicleCatalogService


@dataclass
class AppState:
    monitor: MonitorService
    recorder: RecorderService
    connection: ConnectionService
    lighting: LightingService
    horn: HornService
    vehicle: VehicleControlService
    simulator: VehicleNetworkSimulator
    profiles: ProfileService
    vehicles: VehicleCatalogService
    mapping: MappingLabService
    discovery: LightDiscoveryService


_state: AppState | None = None


def get_state() -> AppState:
    if _state is None:
        raise RuntimeError("App state not initialized")
    return _state


def init_state() -> AppState:
    global _state
    monitor = MonitorService()
    recorder = RecorderService()
    lighting = LightingService()
    horn = HornService()
    vehicles = VehicleCatalogService()
    vehicle = VehicleControlService(lighting=lighting, vehicles=vehicles)
    connection = ConnectionService(monitor=monitor, recorder=recorder)

    # Steering-wheel gesture detector rides the live monitor stream
    monitor.add_listener(vehicle.on_can_message)

    original_connect = connection.connect
    original_disconnect = connection.disconnect

    async def _connect(req):
        state = await original_connect(req)
        vehicle.bind_adapter(connection.adapter)
        return state

    async def _disconnect():
        vehicle.disarm("Disconnected")
        vehicle.bind_adapter(None)
        return await original_disconnect()

    connection.connect = _connect  # type: ignore[method-assign]
    connection.disconnect = _disconnect  # type: ignore[method-assign]

    simulator = VehicleNetworkSimulator(lighting=lighting)

    def _sim_to_monitor(msg) -> None:
        monitor.ingest(msg)
        recorder.ingest(msg)

    simulator.on_message(_sim_to_monitor)
    _state = AppState(
        monitor=monitor,
        recorder=recorder,
        connection=connection,
        lighting=lighting,
        horn=horn,
        vehicle=vehicle,
        simulator=simulator,
        profiles=ProfileService(),
        vehicles=vehicles,
        mapping=MappingLabService(),
        discovery=LightDiscoveryService(vehicle),
    )
    return _state
