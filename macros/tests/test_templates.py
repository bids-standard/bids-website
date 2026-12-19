from macros.macros import return_jinja_env


def test_converter_without_comment_has_no_tooltip():
    template = return_jinja_env().get_template("converters_table_md.jinja")
    converter = {
        "name": "conv",
        "status": "active",
        "data_types": ["mri"],
        "repo_url": "https://github.com/org/conv",
    }

    table = template.render(include=[converter], data_types=["mri"])

    assert "[conv]( https://github.com/org/conv )" in table
    assert "None" not in table


def test_app_without_description_has_no_tooltip():
    template = return_jinja_env().get_template("apps_table_md.jinja")
    app = {
        "gh": "org/app",
        "status": "active",
        "ci": "none",
        "datatype": ["anat"],
        "ds_type": ["raw"],
    }

    table = template.render(include={"apps": [app]})

    assert table.count("[app](https://github.com/org/app)") == 2
    assert "None" not in table
