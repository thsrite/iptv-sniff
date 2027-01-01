import main


ZHEJIANG_M3U = """#EXTM3U
#EXTINF:-1 group-title="央视频道",CCTV-1 综合
http://124.90.44.40:6060/010/2/00000001000000060000000000000469?virtualDomain=010.live_hls.zte.com
#EXTINF:-1 group-title="央视频道",CCTV-2 财经
http://124.90.44.40:6060/010/2/00000001000000060000000000000471?virtualDomain=010.live_hls.zte.com
#EXTINF:-1 group-title="央视频道",CCTV-3 综艺
http://124.90.44.40:6060/010/2/00000001000000060000000000000642?virtualDomain=010.live_hls.zte.com
"""


def test_parse_m3u_keeps_distinct_channels_sharing_same_ip():
    channels = main.parse_m3u(ZHEJIANG_M3U)
    assert len(channels) == 3
    keys = [ch["ip"] for ch in channels]
    assert len(set(keys)) == 3
    assert [ch["name"] for ch in channels] == ["CCTV-1 综合", "CCTV-2 财经", "CCTV-3 综艺"]
    # Deterministic across repeated parses
    assert [ch["ip"] for ch in main.parse_m3u(ZHEJIANG_M3U)] == keys


def test_parse_m3u_preserves_plain_ip_for_unique_multicast_streams():
    m3u = """#EXTM3U
#EXTINF:-1 group-title="央视",CCTV-1
http://192.168.3.2:7788/rtp/239.253.248.77:8000
#EXTINF:-1 group-title="央视",CCTV-2
rtp://239.253.248.78:8000
"""
    channels = main.parse_m3u(m3u)
    assert [ch["ip"] for ch in channels] == ["239.253.248.77", "239.253.248.78"]


def test_parse_m3u_supports_domain_urls_without_ipv4():
    m3u = """#EXTM3U
#EXTINF:-1 group-title="测试",Domain Channel
https://live.example.com/stream/cctv1.m3u8
"""
    channels = main.parse_m3u(m3u)
    assert len(channels) == 1
    assert channels[0]["name"] == "Domain Channel"
    assert channels[0]["ip"]


def test_expand_url_targets_with_range_placeholders():
    # Zero-padded sequence placeholder without {ip}
    targets = main.expand_url_targets(
        "http://124.90.44.40:6060/010/2/0000{001-003}?virtualDomain=zte"
    )
    assert len(targets) == 3
    assert [u for u, _ in targets] == [
        "http://124.90.44.40:6060/010/2/0000001?virtualDomain=zte",
        "http://124.90.44.40:6060/010/2/0000002?virtualDomain=zte",
        "http://124.90.44.40:6060/010/2/0000003?virtualDomain=zte",
    ]
    assert len({k for _, k in targets}) == 3

    # Combined {ip} and port range {8000-8001}
    combo = main.expand_url_targets(
        "http://192.168.2.2:7788/rtp/{ip}:{8000-8001}",
        start_ip="239.0.0.1",
        end_ip="239.0.0.2",
    )
    assert len(combo) == 4
    assert [u for u, _ in combo] == [
        "http://192.168.2.2:7788/rtp/239.0.0.1:8000",
        "http://192.168.2.2:7788/rtp/239.0.0.1:8001",
        "http://192.168.2.2:7788/rtp/239.0.0.2:8000",
        "http://192.168.2.2:7788/rtp/239.0.0.2:8001",
    ]
    assert len({k for _, k in combo}) == 4
