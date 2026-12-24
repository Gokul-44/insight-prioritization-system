from ips.cli import main


def test_examples_command_prints_the_ranking(capsys):
    main(["examples"])
    out = capsys.readouterr().out
    assert "not measured data" in out
    assert out.index("Phone overheating") < out.index("eSIM activation") < out.index("App colour")
    assert "63.9 (Plan) -> 68.8 (Act now)" in out
