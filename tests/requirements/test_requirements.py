"""Test requirements."""
import logging
import os
import unittest
from datetime import datetime
from datetime import timezone
from unittest import mock

from lasso.requirements.requirements import Requirements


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

        with mock.patch("lasso.requirements.requirements.github3") as gh3, mock.patch(
            "lasso.requirements.requirements.Tags", return_value=tags
        ):
            gh3.login.return_value.repository.return_value = repo
            reqs = Requirements("NASA-PDS", "x", release="v4.1.0")
            self.assertEqual(reqs._current_tag, "v4.1.0")
            self.assertEqual(reqs._requirements_tag_map[1]["tags"], {"v4.1.0"})

            reqs = Requirements("NASA-PDS", "x")
            self.assertEqual(reqs._current_tag, "v4.0.2")

    def test_nothing(self):
        """Placeholder to satisfy pytest until we can stub out services for real tests above."""
        pass


if __name__ == "__main__":
    unittest.main()
