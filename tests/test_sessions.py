from rice_pest_detector.sessions import capture_position, group_sessions, merge_groupings


def test_capture_position_reads_each_filename_scheme():
    assert capture_position("img_0725") == ("sequence", 725)
    assert capture_position("6095710224539913189") == ("id19", 6095710224539913189)
    assert capture_position("20251107_142740")[0] == "time"
    assert capture_position("img_20260110_145527")[0] == "time"
    assert capture_position("fam07") is None


def test_burst_frames_share_their_timestamp():
    cover = capture_position("img_20260110_145527_burst001_cover")
    assert cover == capture_position("img_20260110_145527_burst002") == capture_position("img_20260110_145527")


def test_timestamps_are_seconds_apart_regardless_of_prefix():
    a = capture_position("20251107_142740")[1]
    b = capture_position("img_20251107_142840")[1]
    assert b - a == 60


def test_group_sessions_joins_consecutive_numbers_and_close_timestamps():
    groups = set(group_sessions([
        "img_0725", "img_0726", "img_0728",  # 0728 is two away: own session
        "img_20260110_145527_burst001_cover", "img_20260110_145527_burst002", "img_20260110_145627",
        "img_20260110_145728",  # 61 s after 145627: new session
        "fam07",
    ]))
    assert groups == {
        frozenset({"img_0725", "img_0726"}), frozenset({"img_0728"}),
        frozenset({"img_20260110_145527_burst001_cover", "img_20260110_145527_burst002",
                   "img_20260110_145627"}),
        frozenset({"img_20260110_145728"}), frozenset({"fam07"}),
    }


def test_series_do_not_join_each_other():
    # img_0725 and a 19-digit id ending ...0726 are different cameras, not neighbours.
    groups = group_sessions(["img_0725", "6095710224539900726"])
    assert len(groups) == 2


def test_merge_groupings_is_the_transitive_union():
    merged = set(merge_groupings([frozenset({"a", "b"}), frozenset({"c"}), frozenset({"d"})],
                                 [frozenset({"b", "c"}), frozenset({"a"}), frozenset({"d"})]))
    assert merged == {frozenset({"a", "b", "c"}), frozenset({"d"})}
