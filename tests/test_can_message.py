from openflash.models.can_message import CANBus, CANMessage


def test_parse_elm_line():
    msg = CANMessage.from_elm_line("7E8 08 41 00 BE 3F A8 13 AA BB", bus=CANBus.HS_CAN)
    assert msg is not None
    assert msg.can_id == 0x7E8
    assert msg.can_id_hex == "7E8"
    assert msg.dlc == 8
    assert msg.data[0] == 0x41
    assert msg.bus == CANBus.HS_CAN


def test_parse_ignores_prompt():
    assert CANMessage.from_elm_line(">") is None
    assert CANMessage.from_elm_line("OK") is None
