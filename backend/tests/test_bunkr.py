from bunkr import BunkrAdapter


def test_decodes_escaped_javascript_cdn_url():
    encoded = r'"https:\/\/prxp-b.cdn.cr\/storage\/media\/video.mp4"'

    assert BunkrAdapter._decode_javascript_string(encoded) == (
        "https://prxp-b.cdn.cr/storage/media/video.mp4"
    )
