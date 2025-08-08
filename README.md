# 네이버 지도 공유 -> 마크다운

공유된 네이버지도 지도 공유를 불러와 지역별로 정리된 Markdown 가이드를 생성합니다.

## Features
- 짧은 링크 (https://naver.me/..) 또는 공유 링크에서 폴더 ID 추출
- 지역별 그룹핑 및 깔끔한 Markdown 출력
- CLI 제공

## Requirements
- Python 3.9+

## Installation
```bash
pip install -r requirements.txt
```

## Quick Start
1) 예시 설정 복사 후 링크 추가:
```bash
cp config.example.json config.json
```
`config.json` 예시:
```json
{ "favorite_shared_links": ["https://naver.me/xg7GbSiU"] }
```

2) 실행:
```bash
python main.py
```
생성물은 `output/` 디렉터리에 저장됩니다.

## CLI Usage
```bash
python main.py --help
```
자주 쓰는 옵션:
- `--config PATH`: 설정 파일 경로 (기본: `config.json`)
- `--links URL [URL ...]`: 링크를 직접 전달(설정 파일 무시)
- `--output DIR`: Markdown 출력 디렉터리 (기본: `output`)
- `--timeout SECONDS`: HTTP 타임아웃 (기본: 10)
- `--print-json`: 수집된 북마크 JSON 출력
- `--save-json`: 수집된 북마크 JSON 파일 저장
- `--json-output DIR`: JSON 저장 디렉터리 (기본: `output`)
- `-v/--verbose`: 상세 로그

예시:
```bash
python main.py --links https://naver.me/abc123 https://naver.me/xyz789
python main.py --config config.json --output out --print-json -v
python main.py --config config.json --save-json --json-output exported
```

## Config Schema
`config.json`
```json
{
  "favorite_shared_links": [
    "https://naver.me/<shared_link>"
  ]
}
```

## Notes
- 본 도구는 공유 폴더를 Markdown으로 렌더링하기 위해 공개 접근 가능한 엔드포인트를 사용합니다.
- 네이버 이용약관을 준수하세요. 이 프로젝트는 네이버와 무관합니다.
