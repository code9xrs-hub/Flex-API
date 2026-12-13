import re
from typing import Optional
from urllib.parse import unquote, urlsplit

import httpx
from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

app = FastAPI(
    title="MovieBox Video Proxy",
    description="Inbuilt streaming & range-request proxy for MovieBox video, DASH, and subtitle playback",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "HEAD", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Length", "Content-Range", "Accept-Ranges", "Content-Type", "Content-Disposition"],
)

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _srt_to_vtt(srt_text: str) -> str:
    """Convert SRT subtitle text to WebVTT format for HTML5 <track> playback."""
    cleaned = srt_text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    vtt_body = re.sub(
        r"(\d{2}:\d{2}:\d{2}),(\d{3})",
        r"\1.\2",
        cleaned,
    )
    if not vtt_body.lstrip().startswith("WEBVTT"):
        return f"WEBVTT\n\n{vtt_body}"
    return vtt_body


def _guess_filename(target_url: str) -> str:
    path = urlsplit(target_url).path
    name = path.rsplit("/", 1)[-1] if "/" in path else ""
    name = unquote(name).strip()
    return name or "video.mp4"


router = APIRouter()


@router.get("/proxy/health")
async def proxy_health():
    return {"status": "ok", "proxy": "MovieBox Video Proxy"}


@router.api_route("/proxy", methods=["GET", "HEAD"])
async def proxy_media(
    request: Request,
    url: str = Query(..., description="Target media or subtitle URL"),
    ref: Optional[str] = Query(None, description="Referer header to send upstream"),
    ua: Optional[str] = Query(None, description="User-Agent header to send upstream"),
    download: bool = Query(False, description="Force file download via Content-Disposition"),
    vtt: bool = Query(False, description="Convert SRT subtitle response to WebVTT"),
):
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Invalid URL scheme")

    referer = ref or ("https://api3.aoneroom.com/" if "aoneroom.com" in url else "https://moviebox.ph/")
    user_agent = ua or DEFAULT_UA

    upstream_headers = {
        "User-Agent": user_agent,
        "Referer": referer,
        "Accept": "*/*",
        "Accept-Encoding": "identity",
    }

    range_header = request.headers.get("range")
    if range_header:
        upstream_headers["Range"] = range_header

    if vtt:
        async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
            resp = await client.get(url, headers=upstream_headers)
            if resp.status_code >= 400:
                raise HTTPException(status_code=resp.status_code, detail=f"Upstream returned {resp.status_code}")
            vtt_content = _srt_to_vtt(resp.text)
            return Response(
                content=vtt_content.encode("utf-8"),
                media_type="text/vtt; charset=utf-8",
                headers={"Access-Control-Allow-Origin": "*"},
            )

    client = httpx.AsyncClient(follow_redirects=True, timeout=httpx.Timeout(30.0, read=None))
    try:
        req = client.build_request(request.method, url, headers=upstream_headers)
        upstream_resp = await client.send(req, stream=True)
    except Exception as exc:
        await client.aclose()
        raise HTTPException(status_code=502, detail=f"Upstream connection failed: {exc}")

    if upstream_resp.status_code >= 400:
        status = upstream_resp.status_code
        await upstream_resp.aclose()
        await client.aclose()
        raise HTTPException(status_code=status, detail=f"Upstream returned {status}")

    resp_headers = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Expose-Headers": "Content-Length, Content-Range, Accept-Ranges, Content-Type",
        "Accept-Ranges": upstream_resp.headers.get("accept-ranges", "bytes"),
        "Cache-Control": "no-store",
    }

    for h in ("content-length", "content-range", "content-type"):
        val = upstream_resp.headers.get(h)
        if val:
            resp_headers[h.title()] = val

    if "Content-Type" not in resp_headers:
        if ".mpd" in url:
            resp_headers["Content-Type"] = "application/dash+xml"
        elif ".vtt" in url:
            resp_headers["Content-Type"] = "text/vtt; charset=utf-8"
        else:
            resp_headers["Content-Type"] = "video/mp4"

    if download:
        filename = _guess_filename(url)
        resp_headers["Content-Disposition"] = f'attachment; filename="{filename}"'

    if request.method == "HEAD":
        status = upstream_resp.status_code
        await upstream_resp.aclose()
        await client.aclose()
        return Response(status_code=status, headers=resp_headers)

    async def stream_generator():
        try:
            async for chunk in upstream_resp.aiter_bytes(chunk_size=65536):
                yield chunk
        finally:
            await upstream_resp.aclose()
            await client.aclose()

    return StreamingResponse(
        stream_generator(),
        status_code=upstream_resp.status_code,
        headers=resp_headers,
        media_type=resp_headers.get("Content-Type"),
    )


app.include_router(router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("proxy:app", host="0.0.0.0", port=8001, reload=True)
