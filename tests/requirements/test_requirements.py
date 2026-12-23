"""Test requirements."""
import logging
import os
import tempfile
import unittest
from datetime import datetime
from datetime import timezone
from unittest import mock

from lasso.requirements.requirements import Requirements
from lasso.tags.tags import Tags


GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("ADMIN_GITHUB_TOKEN")

logger = logging.getLogger(__name__)


class MyTestCase(unittest.TestCase):
    """My test case."""

    # These tests are are failing in the original pds-github-util, so we're commenting-them out here too.

    # def test_get_requirements(self):
    #     """Test getting requirements."""
    #     requirements = Requirements("NASA-PDS", "pds-doi-service", token=GITHUB_TOKEN)
    #     requirement_summary = requirements.get_requirements()
    #     logger.info(requirement_summary)

    # def test_get_requirement_task_map(self):
    #     """Test getting the task map."""
    #     requirements = Requirements("NASA-PDS", "pds-doi-service", token=GITHUB_TOKEN)
    #     _ = requirements._get_requirement_tag_map()

    # def test_generate_requirement_file(self):
    #     """Test generation of the requirement file."""
    #     requirements = Requirements("NASA-PDS", "pds-doi-service", token=GITHUB_TOKEN, dev=True)
    #     requirements.write_requirements(md_file_name="output/REQUIREMENTS.md")

    # def test_generate_requirement_file_in_dir(self):
    #     requirements = Requirements('NASA-PDS', 'pds-doi-service', token=GITHUB_TOKEN, dev=True)
    #     requirements.write_requirements(root_dir='pdsen-corral')

    # def test_generate_requirement_file_in_html(self):
    #     requirements = Requirements('NASA-PDS', 'pds-doi-service', token=GITHUB_TOKEN, dev=True)
    #     requirements.write_requirements(root_dir='pdsen-corral', format='html')

    def test_release_overrides_latest_tag(self):
        """An explicit release is the current tag, and issues closed after the last tag map to it."""
        issue = mock.Mock(
            number=1,
            title="A requirement",
            url="https://example.com/1",
            body="**Applicable requirements**\n#1",
            closed_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
        )
        issue.labels.return_value = []
        repo = mock.Mock()
        repo.issues.return_value = [issue]
        tags = mock.Mock()
        tags.get_latest_tag.return_value = "v4.0.2"
        tags.get_earliest_tag_after.return_value = None
        tags.get_previous_stable_tag_date.return_value = None

        with mock.patch("lasso.requirements.requirements.github3") as gh3, mock.patch(
            "lasso.requirements.requirements.Tags", return_value=tags
        ):
            gh3.login.return_value.repository.return_value = repo
            reqs = Requirements("NASA-PDS", "x", release="v4.1.0")
            self.assertEqual(reqs._current_tag, "v4.1.0")
            self.assertEqual(reqs._requirements_tag_map[1]["tags"], {"v4.1.0"})

            reqs = Requirements("NASA-PDS", "x")
            self.assertEqual(reqs._current_tag, "v4.0.2")

    def test_release_ignores_intervening_dev_tag(self):
        """Issues closed after the previous stable release map to the release, not to a dev tag in between."""
        issue = mock.Mock(
            number=1,
            title="A requirement",
            url="https://example.com/1",
            body="**Applicable requirements**\n#1",
            closed_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
        )
        issue.labels.return_value = []
        repo = mock.Mock()
        repo.issues.return_value = [issue]
        tags = mock.Mock()
        tags.get_earliest_tag_after.return_value = "v4.1.0-dev"
        tags.get_previous_stable_tag_date.return_value = "2026-01-01T00:00:00Z"

        with mock.patch("lasso.requirements.requirements.github3") as gh3, mock.patch(
            "lasso.requirements.requirements.Tags", return_value=tags
        ):
            gh3.login.return_value.repository.return_value = repo
            reqs = Requirements("NASA-PDS", "x", release="v4.1.0")
            self.assertEqual(reqs._requirements_tag_map[1]["tags"], {"v4.1.0"})

            # Closed before the previous stable release: stays with the tag that followed it
            tags.get_previous_stable_tag_date.return_value = "2026-02-01T00:00:00Z"
            reqs = Requirements("NASA-PDS", "x", release="v4.1.0")
            self.assertEqual(reqs._requirements_tag_map[1]["tags"], {"v4.1.0-dev"})

    def test_previous_stable_tag_date_skips_non_stable_tags(self):
        """Dev, SNAPSHOT, rc, and release/ trigger tags are never the previous stable release."""
        with mock.patch("lasso.tags.tags.github3"):
            tags = Tags("NASA-PDS", "x")
        tags.sorted_tags = [
            {"date": "2026-01-01T00:00:00Z", "name": "v4.0.0"},
            {"date": "2026-01-02T00:00:00Z", "name": "v4.1.0-dev"},
            {"date": "2026-01-03T00:00:00Z", "name": "v4.1.0-SNAPSHOT"},
            {"date": "2026-01-04T00:00:00Z", "name": "v4.1.0-rc.1"},
            {"date": "2026-01-05T00:00:00Z", "name": "release/4.1.0"},
            {"date": "2026-01-06T00:00:00Z", "name": "v4.1.0"},
        ]
        self.assertEqual("2026-01-01T00:00:00Z", tags.get_previous_stable_tag_date(exclude=("v4.1.0",)))

    def test_latest_tag_skips_unparseable_tags(self):
        """A ``release/X.Y.Z`` trigger tag is not a version and must not break latest-tag selection."""
        with mock.patch("lasso.tags.tags.github3") as gh3:
            repo = gh3.login.return_value.repository.return_value
            repo.tags.return_value = [
                mock.Mock(),
                mock.Mock(),
                mock.Mock(),
            ]
            for tag, name in zip(repo.tags.return_value, ["v1.2.0", "release/1.2.1", "v1.1.0"]):
                tag.name = name
                tag.commit.sha = "abc"
            repo.commit.return_value.as_dict.return_value = {"commit": {"author": {"date": "2026-01-01T00:00:00Z"}}}
            tags = Tags("NASA-PDS", "x")
            self.assertEqual("v1.2.0", tags.get_latest_tag())

    def test_unclassified_issue_still_marks_requirement_impacted(self):
        """An impacting issue with neither a bug nor enhancement label is listed instead of raising."""
        req_issue = mock.Mock(number=1, title="A requirement", url="https://example.com/1")
        req_issue.labels.return_value = []
        closed_issue = mock.Mock(
            number=2,
            title="Unlabeled work",
            body="**Applicable requirements**\n#1",
            closed_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
        )
        closed_issue.labels.return_value = []
        repo = mock.Mock()
        repo.issues.side_effect = lambda state, **kw: [closed_issue] if state == "closed" else [req_issue]
        repo.issue.return_value = closed_issue
        tags = mock.Mock()
        tags.get_earliest_tag_after.return_value = None
        tags.get_previous_stable_tag_date.return_value = None

        with mock.patch("lasso.requirements.requirements.github3") as gh3, mock.patch(
            "lasso.requirements.requirements.Tags", return_value=tags
        ), tempfile.TemporaryDirectory() as tmp:
            gh3.login.return_value.repository.return_value = repo
            reqs = Requirements("NASA-PDS", "x", release="v4.1.0")
            md_file = reqs.write_requirements(root_dir=tmp)
            with open(md_file) as f:
                content = f.read()
        self.assertIn(":boom:", content)
        self.assertIn("Unlabeled work", content)

    def test_nothing(self):
        """Placeholder to satisfy pytest until we can stub out services for real tests above."""
        pass


if __name__ == "__main__":
    unittest.main()
