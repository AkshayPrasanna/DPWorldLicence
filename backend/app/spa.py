"""Serving the built single-page app."""

from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles
from starlette.types import Scope


class SpaStaticFiles(StaticFiles):
    """Static files, with `index.html` as the answer for app routes.

    The UI has real URLs (`/upload`, `/licences/<id>`). On a reload or a shared link the server sees
    that path, which is not a file, so it must hand back the app and let it route. A path that
    looks like a file (`/assets/missing.js`) stays a genuine 404.
    """

    async def get_response(self, path: str, scope: Scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            looks_like_a_file = "." in path.rsplit("/", 1)[-1]
            if exc.status_code != 404 or looks_like_a_file:
                raise
            return await super().get_response("index.html", scope)
