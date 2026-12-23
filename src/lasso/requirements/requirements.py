"""Requirements."""
import glob
import logging
import os
import re
import shutil

import github3
from mdutils import MdUtils

from ..html.md_to_html import md_to_html
from ..tags.tags import Tags

logger = logging.getLogger(__name__)


class NoAppropriateVersionFoundError(Exception):
    """Error indicating we could not find an appropriate version."""

    pass


class Requirements:
    """Requirements."""

    ISSUE_TYPES = ["bug", "enhancement"]
    OTHER_ISSUE_TYPE = "other"

    def __init__(self, org, repo, token=None, dev=False, release=None):
        """Initializer.

        If ``release`` is given (e.g., ``v4.1.0``), it is used as the current version even if that tag
        does not exist yet, and issues closed after the latest existing tag are treated as part of it.
        Otherwise the latest existing tag is the current version.
        """
        self._organization = org
        self._repository = repo
        self._dev = dev
        self._release = release

        gh = github3.login(token=token)
        self._repo = gh.repository(self._organization, self._repository)
        self._requirements = self._get_requirements_from_issues()
        self._tags = Tags(org, repo, token=token)
        self._current_tag = self._release or self._tags.get_latest_tag(self._dev)
        self._requirements_tag_map = self._get_requirement_tag_map()

    def _get_requirement_topic(self, issue):
        """Get the requirment topic."""
        requirement_topic = None
        for label in issue.labels():
            if label.name.startswith("requirement-topic"):
                requirement_topic = label.name.split(":")[1]
                continue

        if not requirement_topic:
            requirement_topic = "default"

        return requirement_topic

    def _get_requirements_from_issues(self):
        """Get requirements from issues."""
        summary = {}

        for issue in self._repo.issues(state="all", direction="asc", labels="requirement"):
            requirement_topic = self._get_requirement_topic(issue)
            if requirement_topic not in summary.keys():
                summary[requirement_topic] = []
            summary[requirement_topic].append({"number": issue.number, "title": issue.title, "link": issue.url})

        return summary

    def _get_requirement_tag_map(self):
        """Get a requirement tag map."""
        requirements_tag_map = {}
        # Everything closed after the previous stable release belongs to the upcoming release, even if
        # development tags were created in between.
        release_cutoff = (
            self._tags.get_previous_stable_tag_date(exclude=(self._release,)) if self._release else None
        )
        for issue in self._repo.issues(state="closed", direction="asc"):
            if issue.body:
                body_sections = issue.body.split("**Applicable requirements")
                if len(body_sections) > 1:
                    impacted_requirements_str = body_sections[1]
                    prog = re.compile("#[0-9]+")
                    requirements = prog.findall(impacted_requirements_str)
                    requirements = [
                        int(req[1:]) for req in requirements
                    ]  # remove leading # and convert to int to be consistent with requirement dictionnary
                    for req in requirements:
                        if req not in requirements_tag_map.keys():
                            requirements_tag_map[req] = {"issues": set(), "tags": set()}
                        issue_date_isoz = issue.closed_at.isoformat().replace("+00:00", "Z")
                        earliest_tag_closed_after = self._tags.get_earliest_tag_after(issue_date_isoz)
                        if (
                            earliest_tag_closed_after is None
                            or (
                                self._release
                                and earliest_tag_closed_after == "release/" + self._release.lstrip("v")
                            )
                            or (release_cutoff and issue_date_isoz > release_cutoff)
                        ):
                            # Map the roundup trigger tag to the upcoming release as well.
                            earliest_tag_closed_after = self._release
                        requirements_tag_map[req]["issues"].add(issue.number)
                        requirements_tag_map[req]["tags"].add(earliest_tag_closed_after)
        return requirements_tag_map

    def get_requirements(self):
        """Get the requirements."""
        return self._requirements

    @staticmethod
    def _version_paragraph_intro(versions_len):
        """Get the version paragraph intro."""
        if versions_len == 0:
            return ""
        elif versions_len == 1:
            return "The version implementing or impacting this requirement is:"
        else:
            return "The versions implementing or impacting this requirement are:"

    @staticmethod
    def _issue_is_bug_or_enhancement(issue):
        """Get an appropriate label."""
        for label in issue.labels():
            if label.name in Requirements.ISSUE_TYPES:
                return label.name

    def _clean_previous_dev_requirements(self, root_dir):
        """Clean previous developemnt requirements."""
        if self._dev:
            requirement_version_dev_dirs = glob.glob(os.path.join(root_dir, "*" + Tags.PYTHON_DEV_SUFFIX))
            requirement_version_dev_dirs.extend(glob.glob(os.path.join(root_dir, "*" + Tags.JAVA_DEV_SUFFIX)))

            for dir in requirement_version_dev_dirs:
                if dir != self._current_tag:
                    shutil.rmtree(dir)

    def write_requirements(self, root_dir=".", md_file_name=None, format="md"):
        """Write the requirements."""
        if not md_file_name:
            if self._current_tag:
                md_file_name = os.path.join(root_dir, self._current_tag, "REQUIREMENTS.md")
            else:
                dev_or_stable = "dev" if self._dev else "stable"
                raise NoAppropriateVersionFoundError("No suitable version for " + dev_or_stable + "release")

        os.makedirs(os.path.dirname(md_file_name), exist_ok=True)
        requirements_md = MdUtils(file_name=md_file_name, title="Requirements Summary")

        for req_topic in self._requirements:
            requirements_md.new_header(level=1, title=req_topic)
            for req in self._requirements[req_topic]:
                impacted = (
                    self._current_tag in self._requirements_tag_map[req["number"]]["tags"]
                    if req["number"] in self._requirements_tag_map
                    else False
                )
                impacted_icon = ":boom:" if impacted else ""
                title = f"{req['title']} ([#{req['number']}](https://github.com/{self._repo}/"
                title += f"issues/{req['number']})) {impacted_icon}"
                requirements_md.new_header(level=2, title=title)
                if impacted:
                    issue_lines = {t: [] for t in Requirements.ISSUE_TYPES}
                    issue_lines[Requirements.OTHER_ISSUE_TYPE] = []
                    for n in sorted(self._requirements_tag_map[req["number"]]["issues"]):
                        issue = self._repo.issue(n)
                        bug_or_enhancement = (
                            Requirements._issue_is_bug_or_enhancement(issue) or Requirements.OTHER_ISSUE_TYPE
                        )
                        issue_lines[bug_or_enhancement].append(
                            f"{issue.title} ([#{n}](https://github.com/{self._repo}/issues/{n}))"
                        )

                    for issue_type, issue_list in issue_lines.items():
                        if len(issue_lines[issue_type]):
                            requirements_md.new_paragraph(f"The {issue_type} issues which impact this requirements are:"
                                                          if issue_type == Requirements.OTHER_ISSUE_TYPE
                                                          else f"The {issue_type}s which impact this requirements are:")
                            requirements_md.new_list(issue_list)

                else:
                    requirements_md.new_paragraph("This requirement is not impacted by the current version")

        requirements_md.create_md_file()
        if format == "md":
            return md_file_name
        if format == "html":
            html_file_name = md_file_name.replace(".md", ".html")
            return md_to_html(
                md_file_name,
                html_file_name,
                {"name": self._repo, "description": self._repo.description, "tag": self._current_tag},
            )
        else:
            logger.error(f"output format {format} is not supported")
            return ""

        self._clean_previous_dev_requirements(root_dir)
