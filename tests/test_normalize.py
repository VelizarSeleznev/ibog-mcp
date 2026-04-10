from ibog_mcp.normalize import infer_node_type, normalize_relative_link


def test_infer_node_type_self_evaluation() -> None:
    assert infer_node_type("Selvevaluering: Osmose", "/?id=379", "1.5 Osmose (C)") == "self_evaluation"


def test_infer_node_type_exercise() -> None:
    assert infer_node_type("Opgaver: Osmose", "/?id=360", "1.5 Osmose (C)") == "exercise"


def test_normalize_relative_link() -> None:
    assert normalize_relative_link("https://bio-aktivator.systime.dk/", "/?id=502") == "https://bio-aktivator.systime.dk/?id=502"
