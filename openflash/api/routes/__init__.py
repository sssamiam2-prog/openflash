from fastapi import APIRouter

from . import (
    connection,
    diagnostics,
    discovery,
    horn,
    host,
    lighting,
    mapping,
    monitor,
    ports,
    profiles,
    recordings,
    simulation,
    vehicle,
    vehicles,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(ports.router, tags=["ports"])
api_router.include_router(connection.router, tags=["connection"])
api_router.include_router(monitor.router, tags=["monitor"])
api_router.include_router(recordings.router, tags=["recordings"])
api_router.include_router(simulation.router, tags=["simulation"])
api_router.include_router(lighting.router, tags=["lighting"])
api_router.include_router(horn.router, tags=["horn"])
api_router.include_router(vehicle.router, tags=["vehicle"])
api_router.include_router(vehicles.router, tags=["vehicles"])
api_router.include_router(profiles.router, tags=["profiles"])
api_router.include_router(diagnostics.router, tags=["diagnostics"])
api_router.include_router(host.router, tags=["host"])
api_router.include_router(mapping.router, tags=["mapping"])
api_router.include_router(discovery.router, tags=["discovery"])
