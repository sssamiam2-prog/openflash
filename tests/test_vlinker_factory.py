from openflash.hardware.discovery import infer_adapter_kind
from openflash.hardware.factory import create_adapter
from openflash.models.connection import PortInfo


def test_factory_vlinker():
    ad = create_adapter("vlinker_fd")
    assert ad.adapter_type == "vlinker_fd"
    assert any(c.value == "multi_bus" for c in ad.capabilities())


def test_infer_vlinker_from_port():
    p = PortInfo(
        device="COM7",
        description="vLinker FD",
        hwid="BTHENUM",
        likely_elm327=True,
        notes="Bluetooth SPP",
    )
    assert infer_adapter_kind(p) == "vlinker_fd"


def test_infer_bluetooth_obd_defaults_vlinker():
    p = PortInfo(
        device="COM9",
        description="Standard Serial over Bluetooth link",
        hwid="BTHENUM\\{00001101}",
        likely_elm327=True,
        notes="Bluetooth SPP serial port",
    )
    assert infer_adapter_kind(p) == "vlinker_fd"
