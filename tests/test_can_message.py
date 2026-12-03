from openflash.models.can_message import CANBus, CANMessage


def test_parse_elm_line():
    msg = CANMessage.from_elm_line("7E8 08 41 00 BE 3F A8 13 AA BB", bus=CANBus.HS_CAN)
    assert msg is not None
    assert msg.can_id == 0x7E8
    assert msg.can_id_hex == "7E8"
    assert msg.dlc == 8
    assert msg.data[0] == 0x41
    assert msg.bus == CANBus.HS_CAN


def test_parse_atma_caf0_no_dlc():
    # Real CH340 ELM clone ATMA line: ID + 8 data bytes, no DLC field
    msg = CANMessage.from_elm_line("333 00 70 00 00 00 00 00 00", bus=CANBus.HS_CAN)
    assert msg is not None
    assert msg.can_id == 0x333
    assert msg.dlc == 8
    assert msg.data == [0x00, 0x70, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]


def test_parse_compact_elm_line():
    msg = CANMessage.from_elm_line("7E8084100BE3FA81300", bus=CANBus.HS_CAN)
    assert msg is not None
    assert msg.can_id == 0x7E8
    assert msg.dlc == 8
    assert msg.data[0] == 0x41


def test_parse_ignores_prompt():
    assert CANMessage.from_elm_line(">") is None
    assert CANMessage.from_elm_line("OK") is None
    assert CANMessage.from_elm_line("BUFFER FULL") is None
