from pathlib import Path
import math

import numpy as np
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
    dup_cnt = summarize_duplicates(df)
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


def _render_detailed_eda_sections(df: pd.DataFrame) -> list[list[str]]:
    """상세 수치 통계, IQR 후보, 범주형 빈도 섹션을 리포트에 추가합니다."""
    sections = []

    numeric_summary = summarize_numeric_columns(df)
    if not numeric_summary.empty:
        sections.append([
            "## 5. 수치형 컬럼 기술 통계",
            numeric_summary.to_markdown(index=True),
        ])

    outlier_summary = find_iqr_outlier_candidates(df)
    if not outlier_summary.empty:
        sections.append([
            "## 6. IQR 기준 이상치 후보",
            "이 결과는 확인할 값 후보이며, 그 자체로 데이터 오류를 뜻하지 않습니다.",
            outlier_summary.to_markdown(index=True),
        ])

    categorical_summaries = summarize_categorical_columns(df)
    if categorical_summaries:
        category_lines = ["## 7. 범주형 컬럼 값별 분포"]
        for column, distribution in categorical_summaries.items():
            category_lines.extend([
                f"### `{column}`",
                distribution.to_markdown(index=True),
            ])
        sections.append(category_lines)

    return sections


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
    sections.extend(_render_detailed_eda_sections(df))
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


def _display_markdown_heading(text: str) -> None:
    """노트북 출력에서 그래프 묶음의 제목을 Markdown으로 표시합니다."""
    try:
        from IPython.display import Markdown, display
        display(Markdown(text))
    except ImportError:
        print(text.replace("#", "").strip())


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
    show_plots: bool = True,
    max_categories: int = 12,
    bins_by_column: dict | None = None,
) -> str:
    """DataFrame 1개를 상세 분석하고 리포트와 선택적 그래프를 표시합니다."""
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
    if show_plots:
        _display_markdown_heading("## 8. 분포 그래프")
        _display_markdown_heading("### 이산형 수치 컬럼")
        plot_discrete_distributions(
            df,
            bins_by_column=bins_by_column,
            max_categories=max_categories,
        )
        _display_markdown_heading("### 연속형 수치 컬럼")
        plot_continuous_distributions(df)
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
    show_plots: bool = False,
    max_categories: int = 12,
    bins_by_column: dict | None = None,
) -> None:
    """폴더 내 파일별 상세 리포트를 출력/저장합니다.

    수치 통계, IQR 이상치 후보, 범주형 분포는 항상 포함합니다.
    파일이 많을 때 그래프가 과도하게 늘어나지 않도록 그래프 표시는 기본적으로 꺼져 있습니다.
    """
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
            show_plots=show_plots,
            max_categories=max_categories,
            bins_by_column=bins_by_column,
        )

# =====================================================================
# 5. 상세 EDA 요약 및 시각화
# =====================================================================

def summarize_duplicates(data: pd.DataFrame) -> int:
    """완전히 같은 값으로 이루어진 중복 행 수를 반환합니다."""
    return int(data.duplicated().sum())


def summarize_numeric_columns(data: pd.DataFrame) -> pd.DataFrame:
    """수치형 컬럼의 기술 통계와 0인 값의 비율을 계산합니다."""
    numeric = data.select_dtypes(include="number").replace([np.inf, -np.inf], np.nan)
    if numeric.empty:
        return pd.DataFrame()

    summary = numeric.describe().T
    summary["0 비율(%)"] = (numeric.eq(0).mean() * 100).round(2)
    return summary


def find_iqr_outlier_candidates(data: pd.DataFrame) -> pd.DataFrame:
    """IQR 기준으로 각 수치형 컬럼의 이상치 후보 범위와 개수를 계산합니다.

    IQR은 3사분위수(Q3)와 1사분위수(Q1)의 차이입니다.
    Q1 - 1.5*IQR보다 작거나 Q3 + 1.5*IQR보다 큰 값은 확인 후보로 표시합니다.
    이 표시는 데이터 오류 판정이 아닙니다.
    """
    numeric = data.select_dtypes(include="number").replace([np.inf, -np.inf], np.nan)
    candidates = []

    for column in numeric.columns:
        values = numeric[column].dropna()
        if values.empty:
            continue

        q1, q3 = values.quantile([0.25, 0.75])
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        is_candidate = values.lt(lower) | values.gt(upper)
        candidates.append({
            "컬럼": column,
            "IQR 하한": lower,
            "IQR 상한": upper,
            "이상치 후보 수": int(is_candidate.sum()),
            "이상치 후보 비율(%)": round(float(is_candidate.mean() * 100), 2),
            "관측 최솟값": values.min(),
            "관측 최댓값": values.max(),
        })

    if not candidates:
        return pd.DataFrame()
    return pd.DataFrame(candidates).set_index("컬럼")


def summarize_categorical_columns(
    data: pd.DataFrame,
    max_unique: int = 20,
) -> dict[str, pd.DataFrame]:
    """종류가 적은 문자/범주형 컬럼의 값별 건수와 비율을 반환합니다."""
    categorical = data.select_dtypes(include=["object", "string", "category", "bool"])
    summaries = {}

    for column in categorical.columns:
        if data[column].nunique(dropna=False) > max_unique:
            continue
        counts = data[column].value_counts(dropna=False)
        ratio = (counts / len(data) * 100).round(2) if len(data) else counts.astype(float)
        summaries[str(column)] = pd.DataFrame({"건수": counts, "비율(%)": ratio})

    return summaries


def _display_eda_item(item) -> None:
    """Jupyter에서는 결과를 표시하고, 일반 Python에서는 텍스트로 출력합니다."""
    try:
        from IPython.display import display
        display(item)
    except ImportError:
        print(item)


def _prepare_plotting():
    """시각화 패키지를 불러오고, 설치되어 있으면 한글 글꼴을 설정합니다."""
    try:
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise ImportError(
            "그래프 기능에는 matplotlib가 필요합니다. "
            "노트북에서 `%pip install matplotlib`을 실행하세요."
        ) from error

    try:
        import koreanize_matplotlib  # noqa: F401
    except ImportError:
        pass
    return plt


def _plot_grid(data: pd.DataFrame, columns: list, plot_one, title: str) -> None:
    """여러 컬럼 그래프를 최대 3열의 격자로 표시합니다."""
    if not columns:
        return

    plt = _prepare_plotting()
    column_count = min(3, len(columns))
    row_count = math.ceil(len(columns) / column_count)
    figure, axes = plt.subplots(
        row_count,
        column_count,
        figsize=(5 * column_count, 4 * row_count),
        squeeze=False,
    )
    try:
        for axis, column in zip(axes.flat, columns):
            plot_one(axis, data[column], column)
        for axis in list(axes.flat)[len(columns):]:
            axis.set_visible(False)
        figure.suptitle(title, y=0.99, fontsize=14, fontweight="bold")
        figure.tight_layout(rect=(0, 0, 1, 0.94))
        _display_eda_item(figure)
    finally:
        plt.close(figure)


def plot_discrete_distributions(
    data: pd.DataFrame,
    bins_by_column: dict | None = None,
    max_categories: int = 12,
) -> None:
    """정수형 컬럼은 종류 수에 따라 막대그래프 또는 히스토그램으로 표시합니다."""
    discrete = data.select_dtypes(include=["integer"])
    discrete = discrete.replace([np.inf, -np.inf], np.nan)
    discrete = discrete.loc[:, discrete.nunique(dropna=True).gt(1)]
    if discrete.empty:
        _display_eda_item("그래프로 표시할 정수형 컬럼이 없습니다.")
        return

    bins_by_column = bins_by_column or {}
    category_counts = discrete.nunique(dropna=True)
    bar_columns = category_counts[category_counts <= max_categories].index.tolist()
    histogram_columns = category_counts[category_counts > max_categories].index.tolist()

    def draw_bars(axis, series, column):
        counts = series.dropna().value_counts().sort_index()
        axis.bar(counts.index.astype(str), counts.values, edgecolor="white")
        axis.set_xlabel("관측값")
        axis.set_ylabel("건수")
        axis.grid(axis="y", alpha=0.25)
        axis.set_title(str(column))

    def draw_histogram(axis, series, column):
        axis.hist(series.dropna(), bins=bins_by_column.get(column, "auto"), edgecolor="white")
        axis.set_xlabel("값의 구간")
        axis.set_ylabel("건수")
        axis.grid(axis="y", alpha=0.25)
        axis.set_title(str(column))

    _plot_grid(discrete, bar_columns, draw_bars, "종류가 적은 정수형 값의 빈도")
    _plot_grid(discrete, histogram_columns, draw_histogram, "정수형 값의 구간별 빈도")


def plot_continuous_distributions(data: pd.DataFrame) -> None:
    """실수형 컬럼의 분포를 바이올린 그래프로 표시합니다."""
    continuous = data.select_dtypes(include=["floating"])
    continuous = continuous.replace([np.inf, -np.inf], np.nan)
    columns = [
        column for column in continuous.columns
        if continuous[column].nunique(dropna=True) > 1
    ]
    if not columns:
        _display_eda_item("그래프로 표시할 연속형 실수 컬럼이 없습니다.")
        return

    def draw_violin(axis, series, column):
        values = series.dropna().to_numpy(dtype=float)
        if len(values) >= 2:
            axis.violinplot(values, showmedians=True)
            axis.set_xticks([])
            axis.set_ylabel("값")
            axis.grid(axis="y", alpha=0.25)
        else:
            axis.text(0.5, 0.5, "표시할 값이 부족합니다.", ha="center", va="center")
            axis.set_xticks([])
            axis.set_yticks([])
        axis.set_title(str(column))

    _plot_grid(continuous, columns, draw_violin, "실수형 컬럼의 분포")


def explore_data(
    data: pd.DataFrame,
    name: str = "데이터",
    max_categories: int = 12,
    bins_by_column: dict | None = None,
    show_plots: bool = True,
    **scan_options,
) -> str:
    """상세 리포트와 선택적 그래프를 표시하는 편리한 별칭입니다.

    `scan_options`에는 `quick_scan()`이 받는 설정(예: `save_path`, `n_samples`)을
    전달할 수 있습니다. 반환값은 기존 `quick_scan()`과 같은 Markdown 리포트입니다.
    """
    return quick_scan(
        data,
        source_name=name,
        show_plots=show_plots,
        max_categories=max_categories,
        bins_by_column=bins_by_column,
        **scan_options,
    )
