from dlink_wan_reconnect.router import _REBOOT_NORMAL, parse_uptime, parse_wans

# Trimmed real replies from a DSL-X1852E; public IPs replaced with documentation ranges.
STATUS_JS = """
//var connIP = "198.51.100.9";
var pvc_counts=1;
// num 1
var vArrayStr = "2_INTERNET_R_VID_,";
var Wan_WanName = vArrayStr.split(',');
// num 7
vArrayStr = "up,";
var Wan_Status4 = vArrayStr.split(',');
// num 8
vArrayStr = "203.0.113.5,";
var Wan_IP4 = vArrayStr.split(',');
// num 10
vArrayStr = "203.0.113.1,";
var Wan_GateWay4 = vArrayStr.split(',');
"""
INFO_JS = """
var connIP = "203.0.113.5";
var connIdx = "2";
// num 26
vArrayStr = "PPPoE,";
var Wan_ObtMode = vArrayStr.split(',');
"""


def test_parse_wans_reads_trailing_comma_arrays():
    [wan] = parse_wans(STATUS_JS, INFO_JS)
    assert (wan.name, wan.status, wan.ipv4, wan.gateway, wan.mode) == (
        "2_INTERNET_R_VID_",
        "up",
        "203.0.113.5",
        "203.0.113.1",
        "PPPoE",
    )
    assert wan.active


def test_parse_wans_not_active_when_ip_differs():
    [wan] = parse_wans(STATUS_JS, INFO_JS.replace("203.0.113.5", "192.0.2.7"))
    assert not wan.active


def test_parse_wans_empty_reply():
    assert parse_wans("", "") == []


def test_parse_uptime():
    assert parse_uptime('var connUpTime = "9064";') == 9064
    assert parse_uptime('var connUpTime = "N/A";') is None


def test_reboot_type_is_never_factory_reset():
    assert _REBOOT_NORMAL == 1
