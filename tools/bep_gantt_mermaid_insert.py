"""Creates a Gantt chart for the completed BEPs."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from bids_website.utils import data_dir, root_dir
from rich import print
from ruamel.yaml import YAML

INCLUDE_PATCHES = False
START_DATE = "2014-10"
DATE_FORMAT = "%Y-%m"
Y_AXIS_VALUE = ""


def target_file() -> Path:
    return root_dir() / "docs" / "bep" / "beps.md"


def get_bep_timeline() -> pd.DataFrame:
    completd_beps = data_dir() / "beps" / "beps_completed.yml"

    with Path(completd_beps).open() as f:
        yaml = YAML(typ="safe", pure=True)
        data = yaml.load(f)

    df = []

    # iterate over data in reverse order
    for bep in data:
        StartDoc = bep.get("google_doc_created")
        StartPR = bep.get("pull_request_created")
        Finish = bep.get("pull_request_merged")

        BEP = f"{bep['number']} - {bep['title']}  "

        if StartDoc and StartPR:
            df.append(
                {
                    "BEP": BEP,
                    "Start": StartDoc,
                    "Finish": StartPR,
                    "Resource": "Google Doc",
                }
            )
        if StartPR and Finish:
            df.append(
                {
                    "BEP": BEP,
                    "Start": StartPR,
                    "Finish": Finish,
                    "Resource": "Pull Request",
                }
            )
        if not StartPR:
            df.append(
                {
                    "BEP": BEP,
                    "Start": StartDoc,
                    "Finish": Finish,
                    "Resource": "Google Doc",
                }
            )

    df = pd.DataFrame(df)

    return df


def main():
    df = get_bep_timeline()

    text = """```mermaid
gantt
    title completed BEP timeline
    dateFormat YYYY-MM
    tickInterval 6month
    axisFormat %b-%Y
"""

    for bep in df.BEP.unique():
        bep_df = df[bep == df.BEP]
        google_start = bep_df[
            bep_df.Resource == "Google Doc"
        ].Start.to_numpy()[0]
        google_end = bep_df[bep_df.Resource == "Google Doc"].Finish.to_numpy()[
            0
        ]

        text += f"""    section BEP{bep[:3]}
            Google doc    :{google_start}, {google_end}
"""

        pr_df = bep_df[bep_df.Resource == "Pull Request"]
        if len(pr_df) > 0:
            pr_start = pr_df.Start.to_numpy()[0]
            pr_end = pr_df.Finish.to_numpy()[0]

            text += f"""            Pull request  :{pr_start}, {pr_end}
"""

    text += "```\n"

    print(text)

    # insert into target file
    with Path(target_file()).open() as f:
        lines = f.readlines()

    inser_mermaid_here = False
    with Path(target_file()).open("w") as f:
        for line in lines:
            if line.startswith("<!-- MERMAID GANTT CHART STARTS -->"):
                inser_mermaid_here = True
                f.write("<!-- MERMAID GANTT CHART STARTS -->\n")
                f.write(text)
            if line.startswith("<!-- MERMAID GANTT CHART ENDS -->"):
                inser_mermaid_here = False

            if not inser_mermaid_here:
                f.write(line)


if __name__ == "__main__":
    main()
