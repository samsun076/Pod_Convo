"""The steps of the line. Later tickets add Make the Transcript, Find who is speaking and Write the Summary."""

from collections.abc import Callable

from pod_convo.line import Cancelled, Job, Offline, Step, StepFailed
from pod_convo.updates import Updates
from pod_convo.youtube import BOT_CHECK, NO_ANSWER, DownloadFailed, DownloadStopped, YouTube

BLOCKED = "YouTube blocked the download."
WAIT_THEN_RETRY = "Wait a bit, then Retry."


class GetAudio(Step):
    """6.1 Get the audio: yt-dlp, best Opus audio, no re-encode. On failure: update yt-dlp, try once more."""

    id = "audio"

    def __init__(self, youtube: YouTube, updates: Updates, online: Callable[[], bool]) -> None:
        self._youtube = youtube
        self._updates = updates
        self._online = online

    def run(self, job: Job) -> None:
        if not self._online():
            raise Offline()
        try:
            self._get(job)
        except DownloadFailed:
            if not self._online():
                raise Offline() from None
            self._updates.now()
            try:
                self._get(job)
            except DownloadFailed as failed:
                if not self._online():
                    raise Offline() from None
                message = BLOCKED if failed.reason in (NO_ANSWER, BOT_CHECK) else failed.reason
                raise StepFailed(message, WAIT_THEN_RETRY, failed.details) from None

    def _get(self, job: Job) -> None:
        try:
            job.episode["audio"] = self._youtube.audio(job.episode["id"], job.folder, job.progress, job.cancelled)
        except DownloadStopped:
            raise Cancelled() from None
