from __future__ import annotations

import argparse
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Optional

import requests


DEFAULT_TIMEOUT_SEC = 10
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0 Safari/537.36"
)


def configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(format="[%(levelname)s] %(message)s", level=level)


def fetch_favorite_shared_links(config_path: str) -> List[str]:
    """Read shared folder links from a JSON `config.json`-like file.

    Expected schema: { "favorite_shared_links": ["https://naver.me/...", ...] }
    """
    if not os.path.exists(config_path):
        logging.warning("Config file not found: %s", config_path)
        return []
    with open(config_path, "r", encoding="utf-8") as file:
        config = json.load(file)
    links = config.get("favorite_shared_links", [])
    if not isinstance(links, list):
        logging.warning("favorite_shared_links must be a list")
        return []
    return [str(link) for link in links]


def _build_http_session(timeout_sec: int) -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    # Attach default timeout to session via wrapper
    original_get = session.get

    def get_with_timeout(url: str, *args, **kwargs):  # type: ignore[no-redef]
        if "timeout" not in kwargs:
            kwargs["timeout"] = timeout_sec
        return original_get(url, *args, **kwargs)

    session.get = get_with_timeout  # type: ignore[assignment]
    return session


def extract_shared_folder_id(shared_link: str, session: requests.Session) -> Optional[str]:
    """Resolve a shared link to a Naver Map shared folder ID.

    Accepts various short/redirecting URLs and extracts the `folder/<ID>` segment.
    Returns None if not found.
    """
    try:
        response = session.get(shared_link, allow_redirects=True)
        response.raise_for_status()
    except requests.RequestException as error:
        logging.warning("Failed to resolve link %s: %s", shared_link, error)
        return None

    final_url = response.url or shared_link

    # Examples we support:
    # https://map.naver.com/p/favorite/sharedPlace/folder/<FOLDER_ID>
    # https://map.naver.com/p/favorite/<anything>/folder/<FOLDER_ID>
    patterns = [
        r"https://map\.naver\.com/p/favorite/sharedPlace/folder/([a-zA-Z0-9]+)",
        r"https://map\.naver\.com/p/favorite/[^/]+/folder/([a-zA-Z0-9]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, final_url)
        if match:
            return match.group(1)
    logging.warning("Unable to extract folder ID from url: %s", final_url)
    return None


def get_folder_ids_from_links(links: Iterable[str], session: requests.Session) -> List[str]:
    folder_ids: List[str] = []
    for link in links:
        folder_id = extract_shared_folder_id(link, session)
        if folder_id:
            folder_ids.append(folder_id)
    return folder_ids


def fetch_data_from_api(folder_id: str, session: requests.Session) -> Optional[Dict]:
    url = (
        f"https://pages.map.naver.com/save-pages/api/maps-bookmark/v3/shares/{folder_id}/bookmarks"
    )
    try:
        response = session.get(url)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as error:
        logging.warning(
            "Failed to fetch API for folder %s: %s", folder_id, error)
        return None
    except ValueError as error:
        logging.warning("Invalid JSON for folder %s: %s", folder_id, error)
        return None


@dataclass
class Bookmark:
    bookmark_id: Optional[str]
    sid: Optional[str]
    name: Optional[str]
    px: Optional[float]
    py: Optional[float]
    address: Optional[str]
    category_name: Optional[str]
    available: Optional[bool]

    @property
    def map_link(self) -> Optional[str]:
        return f"https://map.naver.com/p/entry/place/{self.sid}" if self.sid else None


def extract_bookmark_data(data: Dict) -> List[Dict[str, object]]:
    bookmarks: List[Dict[str, object]] = []
    for item in data.get("bookmarkList", []) if isinstance(data, dict) else []:
        bookmark = Bookmark(
            bookmark_id=item.get("bookmarkId"),
            sid=item.get("sid"),
            name=item.get("name"),
            px=item.get("px"),
            py=item.get("py"),
            address=item.get("address"),
            category_name=item.get("mcidName"),
            available=bool(item.get("available")),
        )
        bookmarks.append(
            {
                "bookmarkId": bookmark.bookmark_id,
                "sid": bookmark.sid,
                "name": bookmark.name,
                "px": bookmark.px,
                "py": bookmark.py,
                "address": bookmark.address,
                "mcidName": bookmark.category_name,
                "available": bookmark.available,
                "link": bookmark.map_link,
            }
        )
    return bookmarks


def _extract_region(address: Optional[str]) -> str:
    if not address:
        return "기타"
    parts = address.split()
    if len(parts) >= 2:
        return f"{parts[0]} {parts[1]}"
    return parts[0] if parts else "기타"


def generate_markdown_guide(
    bookmarks: List[Dict[str, object]],
    folder_id: str,
    folder_name: Optional[str] = None,
) -> str:
    """북마크 데이터를 맛집 탐방가이드 Markdown으로 변환"""
    if not bookmarks:
        return ""

    # 지역별 분류
    regions: Dict[str, List[Dict[str, object]]] = {}
    for bookmark in bookmarks:
        region = _extract_region(str(bookmark.get("address") or ""))
        regions.setdefault(region, []).append(bookmark)

    # 정렬: 지역명, 가게명
    sorted_regions = dict(sorted(regions.items(), key=lambda kv: kv[0]))
    for region_name in sorted_regions:
        sorted_regions[region_name] = sorted(
            sorted_regions[region_name], key=lambda b: str(b.get("name") or "")
        )

    # Markdown 생성
    md_content = "# 맛집 탐방가이드"
    if folder_name:
        md_content += f" - {folder_name}"
    md_content += "\n\n"

    md_content += f"생성일: {datetime.now().strftime('%Y년 %m월 %d일')}\n"
    md_content += f"폴더 ID: {folder_id}\n\n"

    total_count = len(bookmarks)
    available_count = sum(1 for b in bookmarks if bool(b.get("available")))

    md_content += "## 📍 개요\n\n"
    md_content += f"- **총 맛집 수**: {total_count}개\n"
    md_content += f"- **이용 가능**: {available_count}개\n"
    region_names = sorted({region.split()[0]
                          for region in sorted_regions.keys()})
    if region_names:
        md_content += f"- **지역**: {', '.join(region_names)}\n\n"

    for region, region_bookmarks in sorted_regions.items():
        md_content += f"## 🍽️ {region} ({len(region_bookmarks)}개소)\n\n"
        for index, bookmark in enumerate(region_bookmarks, 1):
            name = str(bookmark.get("name") or "이름 없음")
            address = str(bookmark.get("address") or "주소 정보 없음")
            mcid_name = str(bookmark.get("mcidName") or "분류 없음")
            available = "✅ 이용가능" if bool(
                bookmark.get("available")) else "❌ 이용불가"
            link = str(bookmark.get("link") or "")

            md_content += f"### {index}. {name}\n\n"
            md_content += f"- **주소**: {address}\n"
            md_content += f"- **분류**: {mcid_name}\n"
            md_content += f"- **상태**: {available}\n"
            if link:
                md_content += f"- **네이버 지도**: [바로가기]({link})\n\n"

    return md_content


def save_markdown_file(content: str, folder_id: str, output_dir: str = "output") -> str:
    """Markdown 내용을 파일로 저장"""
    os.makedirs(output_dir, exist_ok=True)
    filename = f"{folder_id}.md"
    filepath = os.path.join(output_dir, filename)
    with open(filepath, "w", encoding="utf-8") as file:
        file.write(content)
    return filepath


def save_json_file(
    content: object, folder_id: str, output_dir: str = "output", pretty: bool = True
) -> str:
    """북마크(또는 임의의) 데이터를 JSON 파일로 저장"""
    os.makedirs(output_dir, exist_ok=True)
    filename = f"{folder_id}.json"
    filepath = os.path.join(output_dir, filename)
    with open(filepath, "w", encoding="utf-8") as file:
        if pretty:
            json.dump(content, file, ensure_ascii=False, indent=2)
        else:
            json.dump(content, file, ensure_ascii=False, separators=(",", ":"))
    return filepath


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Naver Map shared favorites to Markdown guide"
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to JSON config file with favorite_shared_links",
    )
    parser.add_argument(
        "--links",
        nargs="*",
        default=None,
        help="One or more shared folder links (overrides --config)",
    )
    parser.add_argument(
        "--output",
        default="output",
        help="Directory to write generated Markdown files",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SEC,
        help="HTTP timeout seconds",
    )
    parser.add_argument(
        "--print-json",
        action="store_true",
        help="Print fetched bookmarks JSON to stdout",
    )
    parser.add_argument(
        "--save-json",
        action="store_true",
        help="Save fetched bookmarks JSON to files",
    )
    parser.add_argument(
        "--json-output",
        default="output",
        help="Directory to write JSON files (default: output)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    configure_logging(args.verbose)

    session = _build_http_session(timeout_sec=args.timeout)

    links: List[str]
    if args.links:
        links = [str(link) for link in args.links]
    else:
        links = fetch_favorite_shared_links(args.config)

    if not links:
        logging.error(
            "No links provided. Use --links or supply a config file.")
        return

    folder_ids = get_folder_ids_from_links(links, session)
    if not folder_ids:
        logging.error("No valid folder IDs found from the provided links.")
        return

    for folder_id in folder_ids:
        data = fetch_data_from_api(folder_id, session)
        bookmarks = extract_bookmark_data(data) if data else []
        if not bookmarks:
            logging.warning("Folder %s: No bookmark data found.", folder_id)
            continue

        if args.print_json:
            print(json.dumps(bookmarks, indent=2, ensure_ascii=False))

        markdown_content = generate_markdown_guide(bookmarks, folder_id)
        if markdown_content:
            path = save_markdown_file(
                markdown_content, folder_id, output_dir=args.output)
            logging.info("맛집 탐방가이드가 생성되었습니다: %s", path)

        if args.save_json:
            json_path = save_json_file(
                bookmarks, folder_id, output_dir=args.json_output, pretty=True
            )
            logging.info("JSON이 저장되었습니다: %s", json_path)


if __name__ == "__main__":
    main()
