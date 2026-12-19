from macros.macros import return_jinja_env


def test_working_group_without_url_is_not_linked():
    template = return_jinja_env().get_template("working_group_table_md.jinja")
    groups = [
        {
            "title": "With URL",
            "url": "https://example.org",
            "status": "active",
        },
        {"title": "Without URL", "url": None, "status": "active"},
    ]

    table = template.render(include=groups, status="active")

    assert "| [With URL](https://example.org) |" in table
    assert "| Without URL |" in table
    assert "(None)" not in table
