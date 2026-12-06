from shared.geometry import foot_point, point_in_polygon


def test_concave_polygon_accepts_inside_and_boundary_points_in_either_order():
    polygon = ((0, 0), (10, 0), (10, 10), (5, 5), (0, 10))
    for vertices in (polygon, polygon[::-1]):
        assert point_in_polygon((5, 4), vertices)
        assert point_in_polygon((5, 5), vertices)
        assert point_in_polygon((2, 0), vertices)
        assert not point_in_polygon((5, 9), vertices)
        assert not point_in_polygon((11, 0), vertices)


def test_foot_point_is_bottom_centre():
    assert foot_point((10, 20, 30, 80)) == (20.0, 80.0)
