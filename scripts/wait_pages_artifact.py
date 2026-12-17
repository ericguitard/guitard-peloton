"""Wait for the exact Pages upload to become visible through GitHub's REST API."""
import json
import os
import sys
import time
import urllib.error
import urllib.request


class ArtifactError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def wait_for_artifact(fetch, name, artifact_id, *, attempts=24, pause=time.sleep):
    if not name or not str(artifact_id).isdigit():
        raise ArtifactError("The Pages upload did not provide a valid artifact identity.")
    for attempt in range(attempts):
        try:
            artifacts = fetch()
        except (urllib.error.URLError, TimeoutError) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code < 500:
                raise ArtifactError("GitHub denied the artifact metadata request; check Actions read permission.") from None
            artifacts = []
        matches = [a for a in artifacts if a.get("name") == name and not a.get("expired")]
        if len(matches) > 1:
            raise ArtifactError("The Pages upload name is ambiguous; refusing to select an artifact.")
        if matches:
            if str(matches[0].get("id")) != str(artifact_id):
                raise ArtifactError("The visible Pages artifact does not match the upload ID.")
            return
        if attempt + 1 < attempts:
            pause(5)
    raise ArtifactError("The uploaded Pages artifact did not become visible before the timeout.")


def fetch_artifacts():
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    token = os.environ.get("GH_TOKEN", "")
    if repository != "ericguitard/guitard-peloton" or not run_id.isdigit() or not token:
        raise ArtifactError("Pages metadata verification requires the trusted repository workflow context.")
    artifacts = []
    for page in range(1, 21):
        request = urllib.request.Request(
            f"https://api.github.com/repos/{repository}/actions/runs/{run_id}/artifacts?per_page=100&page={page}",
            headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "guitard-pages-verifier"},
        )
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=15) as response:
            batch = json.load(response)["artifacts"]
        artifacts.extend(batch)
        if len(batch) < 100:
            return artifacts
    raise ArtifactError("Artifact pagination exceeded the verification limit.")


if __name__ == "__main__":
    try:
        wait_for_artifact(fetch_artifacts, os.environ.get("PAGES_ARTIFACT_NAME", ""), os.environ.get("PAGES_ARTIFACT_ID", ""))
        print("The exact uploaded Pages artifact is visible and ready for deployment.")
    except ArtifactError as error:
        print("::error::" + str(error))
        sys.exit(1)
    except Exception:
        print("::error::Pages artifact metadata verification failed.")
        sys.exit(1)
