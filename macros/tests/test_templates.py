from macros.macros import return_jinja_env


def test_tool_last_commit_badge_only_for_github_and_gitlab():
    template = return_jinja_env().get_template("tools_table_md.jinja")
    tools = [
        {"name": "gh", "repo_url": "https://github.com/org/gh/tree/main/sub"},
        {"name": "gl", "repo_url": "https://gitlab.com/group/gl"},
        {"name": "docs", "repo_url": "https://docs.example.org"},
        {"name": "other-gitlab", "repo_url": "https://gitlab.example.org/a/b"},
        {"name": "none", "url": "https://example.org"},
    ]

    table = template.render(include=tools, category=None)

    assert "img.shields.io/github/last-commit/org/gh?" in table
    assert "img.shields.io/gitlab/last-commit/group/gl?" in table
    assert table.count("last-commit") == 2


def test_converter_last_commit_badge_only_for_github_and_gitlab():
    template = return_jinja_env().get_template("converters_table_md.jinja")
    converters = [
        {
            "name": name,
            "status": "active",
            "data_types": ["mri"],
            "repo_url": repo_url,
            "comment": "c",
        }
        for name, repo_url in (
            ("sub", "https://github.com/org/utils/tree/master/sub"),
            ("gl", "https://gitlab.com/group/gl"),
            ("elsewhere", "https://example.org/conv"),
        )
    ]

    table = template.render(include=converters, data_types=["mri"])

    assert "img.shields.io/github/last-commit/org/utils?" in table
    assert "img.shields.io/gitlab/last-commit/group/gl?" in table
    assert table.count("last-commit") == 2
