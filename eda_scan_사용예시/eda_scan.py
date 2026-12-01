from pathlib import Path
import pandas as pd


# =====================================================================
# 1. 파일 입출력 (경로 조회 / 리포트 저장)
# =====================================================================

def list_raw_files(
    dir_path: str | Path = "./outputs/data/raw/job_platform",
    pattern: str = "*",
    recursive: bool = False,
    sort_by_name: bool = True,
) -> list[str]:
    """폴더 내 파일명 목록을 반환합니다."""
    target_dir = Path(dir_path)

    # 잘못된 경로를 조기에 걸러 뒤쪽 로직의 오류를 방지
    if not target_dir.exists():
        raise FileNotFoundError(f"경로가 존재하지 않습니다: {target_dir}")
    if not target_dir.is_dir():
        raise NotADirectoryError(f"디렉터리가 아닙니다: {target_dir}")

    iterator = target_dir.rglob(pattern) if recursive else target_dir.glob(pattern)
    files = [p.name for p in iterator if p.is_file()]

    return sorted(files) if sort_by_name else files


def save_markdown_report(markdown_text: str, output_path: str | Path) -> None:
    """Markdown 문자열을 파일로 저장합니다."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)  # 저장 폴더가 없어도 자동 생성
    path.write_text(markdown_text, encoding="utf-8")


def _extract_stem(source_name: str | Path | None) -> str | None:
    """파일명에서 첫 번째 '.' 앞부분(stem)만 추출합니다."""
    if not source_name:
        return None
    return Path(source_name).name.split(".", 1)[0]


# =====================================================================
# 2. 데이터 요약 및 이상 신호 감지
# =====================================================================

def summarize_columns(df: pd.DataFrame, top_cat: int = 5) -> pd.DataFrame:
    """컬럼별 타입, 결측 비율, 고유값 수, 대표 요약값을 계산합니다."""
    rows = []
    n_rows = len(df)

    for col in df.columns:
        s = df[col]
        null_cnt = int(s.isna().sum())
        null_pct = round(null_cnt / n_rows * 100, 1) if n_rows > 0 else 0.0
        nunique = int(s.nunique(dropna=True))

        row = {
            "column": col,
            "dtype": str(s.dtype),
            "null_cnt": null_cnt,
            "null_%": null_pct,
            "nunique": nunique,
            "min": None,
            "median": None,
            "max": None,
            "samples": None,
        }

        # 수치형은 분포 범위(min/median/max), 범주형은 소수 고유값 샘플만 기록
        if pd.api.types.is_numeric_dtype(s):
            row["min"] = s.min()
            row["median"] = s.median()
            row["max"] = s.max()
        elif 0 < nunique <= top_cat:
            row["samples"] = ", ".join(map(str, s.dropna().unique()[:top_cat]))

        rows.append(row)

    return pd.DataFrame(rows)


def detect_scan_signals(
    df: pd.DataFrame,
    summary_df: pd.DataFrame,
    high_null_pct: float = 20.0,
) -> list[dict[str, str]]:
    """우선 탐색할 만한 단순 이상/특이 신호를 컬럼별로 모읍니다."""
    signals = []

    for _, item in summary_df.iterrows():
        col = item["column"]
        s = df[col]
        reasons = []

        if item["nunique"] <= 1:
            reasons.append("단일값(고정)")
        if item["null_%"] >= high_null_pct:
            reasons.append(f"결측많음(>={high_null_pct}%)")
        if pd.api.types.is_numeric_dtype(s) and (s < 0).any():
            reasons.append("음수존재")

        if reasons:
            signals.append({
                "column": col,
                "dtype": item["dtype"],
                "note": ", ".join(reasons),
            })

    return signals


# =====================================================================
# 3. Markdown 리포트 조립 및 출력
# =====================================================================

def _format_cell(val) -> str:
    """Markdown 표가 깨지지 않도록 결측값과 특수문자('|', 줄바꿈)를 정리합니다."""
    if pd.isna(val):
        return "-"
    return str(val).replace("|", "\\|").replace("\n", " ")


def _render_overview_section(df: pd.DataFrame, file_stem: str | None) -> list[str]:
    """1. 기본 구조 섹션을 생성합니다."""
    dup_cnt = int(df.duplicated().sum())
    lines = ["## 1. 기본 구조"]
    if file_stem:
        lines.append(f"- **테이블:** `{file_stem}`")
    lines.extend([
        f"- **크기:** `{df.shape[0]:,}`행 × `{df.shape[1]}`열",
        f"- **중복 행 수:** `{dup_cnt:,}`개",
    ])
    return lines


def _render_sample_rows_section(
    df: pd.DataFrame,
    n_samples: int = 5,
    random_state: int = 42,
) -> list[str]:
    """2. 샘플 데이터(랜덤 N행) Markdown 표를 생성합니다."""
    sample_n = min(n_samples, len(df))
    lines = [f"## 2. 샘플 데이터 (랜덤 {sample_n}행)"]

    if df.empty or sample_n <= 0:
        lines.append("- 샘플로 표시할 행이 없습니다.")
        return lines

    # 매번 같은 샘플을 보도록 random_state를 고정
    sampled_df = df.sample(n=sample_n, random_state=random_state)
    headers = [str(col) for col in sampled_df.columns]

    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")

    for _, row in sampled_df.iterrows():
        cells = [_format_cell(row[col]) for col in sampled_df.columns]
        lines.append("| " + " | ".join(cells) + " |")

    return lines


def _render_summary_table(summary_df: pd.DataFrame) -> list[str]:
    """3. 컬럼 요약 Markdown 표를 생성합니다."""
    headers = [
        "column", "dtype", "null_cnt", "null_%",
        "nunique", "min", "median", "max", "samples",
    ]
    lines = [
        "## 3. 컬럼 요약",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for _, row in summary_df[headers].iterrows():
        cells = [_format_cell(row[h]) for h in headers]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def _render_signals_section(signals: list[dict[str, str]]) -> list[str]:
    """4. 우선 탐색 후보 메모 섹션을 생성합니다."""
    lines = ["## 4. 우선 탐색 후보 메모"]
    if not signals:
        lines.append("- 눈에 띄는 단순 이상 신호 없음 → 컬럼 간 관계/시간 추이부터 탐색 추천")
        return lines

    for sig in signals:
        lines.append(f"- **`{sig['column']}`** (`{sig['dtype']}`) → {sig['note']}")
    return lines


def build_scan_report(
    df: pd.DataFrame,
    summary_df: pd.DataFrame,
    signals: list[dict[str, str]],
    source_name: str | Path | None = None,
    title: str | None = None,
    n_samples: int = 5,
    random_state: int = 42,
) -> str:
    """개별 섹션을 합쳐 최종 Markdown 리포트 문자열을 만듭니다."""
    file_stem = _extract_stem(source_name)
    report_title = title or (
        f"데이터 구조 스캔 리포트 (`{file_stem}`)"
        if file_stem
        else "데이터 구조 스캔 리포트"
    )

    sections = [
        [f"# {report_title}"],
        _render_overview_section(df, file_stem),
        _render_sample_rows_section(df, n_samples=n_samples, random_state=random_state),
        _render_summary_table(summary_df),
        _render_signals_section(signals),
    ]
    return "\n\n".join("\n".join(sec) for sec in sections)


def display_report(report: str, as_markdown: bool = True) -> None:
    """Jupyter 환경이면 Markdown으로, 일반 터미널이면 텍스트로 출력합니다."""
    if as_markdown:
        try:
            from IPython.display import Markdown, display
            display(Markdown(report))
            return
        except ImportError:
            pass
    print(report)


# =====================================================================
# 4. 실행 진입점 (단일 DataFrame / 폴더 일괄 스캔)
# =====================================================================

def quick_scan(
    df: pd.DataFrame,
    source_name: str | Path | None = None,
    top_cat: int = 5,
    high_null_pct: float = 20.0,
    n_samples: int = 5,
    random_state: int = 42,
    title: str | None = None,
    save_path: str | Path | None = None,
    as_markdown_display: bool = True,
) -> str:
    """DataFrame 1개에 대해 요약 → 신호 감지 → 리포트 생성/저장/출력을 수행합니다."""
    summary_df = summarize_columns(df, top_cat=top_cat)
    signals = detect_scan_signals(df, summary_df, high_null_pct=high_null_pct)
    report = build_scan_report(
        df,
        summary_df,
        signals,
        source_name=source_name,
        title=title,
        n_samples=n_samples,
        random_state=random_state,
    )

    # 저장 경로가 지정된 경우에만 .md 파일로 기록
    if save_path is not None:
        save_markdown_report(report, save_path)

    display_report(report, as_markdown=as_markdown_display)
    return report


def scan_directory(
    dir_path: str,
    report_dir: str | Path | None = None,
    pattern: str = "*.parquet",
    top_cat: int = 5,
    high_null_pct: float = 20.0,
    n_samples: int = 5,
    random_state: int = 42,
    as_markdown_display: bool = True,
) -> None:
    """폴더 내 대상 파일을 순회하며 스캔 리포트를 출력합니다 (report_dir 지정 시 저장)."""
    raw_dir = Path(dir_path)
    file_names = list_raw_files(raw_dir, pattern=pattern)

    for name in file_names:
        stem = _extract_stem(name)
        df = pd.read_parquet(raw_dir / name)

        # report_dir이 전달된 경우에만 .md 리포트 파일 경로를 생성
        save_path = (
            Path(report_dir) / f"{stem}_scan.md"
            if report_dir is not None and stem is not None
            else None
        )

        quick_scan(
            df,
            source_name=name,
            top_cat=top_cat,
            high_null_pct=high_null_pct,
            n_samples=n_samples,
            random_state=random_state,
            save_path=save_path,
            as_markdown_display=as_markdown_display,
        )