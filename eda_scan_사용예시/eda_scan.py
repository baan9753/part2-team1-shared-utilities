"""초보자도 빠르게 사용할 수 있는 데이터 탐색(EDA) 도구.

`quick_scan()`은 DataFrame 하나를 분석하고, `scan_directory()`는 폴더 안의
Parquet 파일을 차례로 분석합니다. Markdown 보고서에는 표와 그래프 이미지가
포함되며, Jupyter에서는 그래프도 셀 출력에 표시됩니다.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd


def list_raw_files(
    dir_path: str | Path,
    pattern: str = "*.parquet",
    recursive: bool = False,
    sort_by_name: bool = True,
) -> list[str]:
    """폴더 안에서 패턴에 맞는 파일 이름을 반환합니다."""
    folder = Path(dir_path)
    if not folder.exists():
        raise FileNotFoundError(f"폴더를 찾을 수 없습니다: {folder}")
    if not folder.is_dir():
        raise NotADirectoryError(f"폴더 경로가 아닙니다: {folder}")

    candidates = folder.rglob(pattern) if recursive else folder.glob(pattern)
    paths = [path for path in candidates if path.is_file()]
    if sort_by_name:
        paths.sort(key=lambda path: path.name.lower())
    return [path.name for path in paths]


def save_markdown_report(markdown_text: str, output_path: str | Path) -> None:
    """Markdown 보고서를 UTF-8 파일로 저장합니다."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown_text, encoding="utf-8")


def summarize_duplicates(data: pd.DataFrame) -> int:
    """완전히 같은 행의 개수를 반환합니다."""
    return int(data.duplicated().sum())


def summarize_columns(data: pd.DataFrame, top_cat: int = 5) -> pd.DataFrame:
    """컬럼마다 자료형, 결측, 고유값 수와 간단한 예시를 정리합니다."""
    rows = []
    row_count = len(data)

    for column in data.columns:
        series = data[column]
        unique_count = int(series.nunique(dropna=True))
        row = {
            "컬럼": column,
            "자료형": str(series.dtype),
            "결측 수": int(series.isna().sum()),
            "결측 비율(%)": round(float(series.isna().mean() * 100), 2)
            if row_count else 0.0,
            "고유값 수": unique_count,
            "예시 값": "",
        }

        if pd.api.types.is_numeric_dtype(series):
            numeric = pd.to_numeric(series, errors="coerce").replace(
                [np.inf, -np.inf], np.nan
            ).dropna()
            if not numeric.empty:
                row["예시 값"] = ", ".join(
                    str(value) for value in numeric.head(top_cat).tolist()
                )
        elif 0 < unique_count <= top_cat:
            examples = series.dropna().drop_duplicates().head(top_cat).tolist()
            row["예시 값"] = ", ".join(str(value) for value in examples)

        rows.append(row)

    return pd.DataFrame(rows)


def summarize_numeric_columns(data: pd.DataFrame) -> pd.DataFrame:
    """수치형 컬럼의 주요 통계와 0의 비율을 계산합니다."""
    numeric = data.select_dtypes(include="number").replace(
        [np.inf, -np.inf], np.nan
    )
    if numeric.empty:
        return pd.DataFrame()

    result = numeric.describe().T
    result.insert(0, "컬럼", result.index.astype(str))
    result["0 비율(%)"] = (numeric.eq(0).mean() * 100).round(2)
    result.index.name = None
    return result.reset_index(drop=True)


def find_iqr_outlier_candidates(data: pd.DataFrame) -> pd.DataFrame:
    """IQR 기준으로 추가 확인이 필요한 값의 개수와 경계를 계산합니다."""
    numeric = data.select_dtypes(include="number").replace(
        [np.inf, -np.inf], np.nan
    )
    rows = []

    for column in numeric.columns:
        values = numeric[column].dropna()
        if values.empty:
            continue
        q1, q3 = values.quantile([0.25, 0.75])
        spread = q3 - q1
        lower = q1 - 1.5 * spread
        upper = q3 + 1.5 * spread
        candidates = values.lt(lower) | values.gt(upper)
        rows.append({
            "컬럼": str(column),
            "확인 하한": lower,
            "확인 상한": upper,
            "후보 수": int(candidates.sum()),
            "후보 비율(%)": round(float(candidates.mean() * 100), 2),
            "관측 최솟값": values.min(),
            "관측 최댓값": values.max(),
        })

    return pd.DataFrame(rows)


def summarize_categorical_columns(
    data: pd.DataFrame,
    max_unique: int = 20,
) -> dict[str, pd.DataFrame]:
    """고유값 종류가 적은 문자·범주형 컬럼의 빈도와 비율을 계산합니다."""
    categorical = data.select_dtypes(
        include=["object", "string", "category", "bool"]
    )
    summaries = {}

    for column in categorical.columns:
        if data[column].nunique(dropna=False) > max_unique:
            continue
        counts = data[column].value_counts(dropna=False)
        ratio = (counts / len(data) * 100).round(2) if len(data) else counts
        summaries[str(column)] = pd.DataFrame({"건수": counts, "비율(%)": ratio})

    return summaries


def detect_scan_signals(
    data: pd.DataFrame,
    summary_df: pd.DataFrame,
    high_null_pct: float = 20.0,
) -> list[dict[str, str]]:
    """결측이 많거나 값이 하나뿐인 컬럼 등 확인할 신호를 찾습니다."""
    signals = []
    for _, row in summary_df.iterrows():
        name = row["컬럼"]
        reasons = []
        if row["고유값 수"] <= 1:
            reasons.append("값이 하나뿐임")
        if row["결측 비율(%)"] >= high_null_pct:
            reasons.append(f"결측 비율이 {high_null_pct:g}% 이상")

        series = data[name]
        if pd.api.types.is_numeric_dtype(series):
            below_zero = (series < 0).fillna(False).any()
            if below_zero:
                reasons.append("음수 값 포함")
        if reasons:
            signals.append({"컬럼": name, "내용": ", ".join(reasons)})
    return signals


def _safe_cell(value) -> str:
    """Markdown 표에서 결측값과 줄바꿈을 안전하게 표시합니다."""
    if value is None or value is pd.NA:
        return "-"
    try:
        missing = pd.isna(value)
        if isinstance(missing, (bool, np.bool_)) and missing:
            return "-"
    except (TypeError, ValueError):
        pass
    return str(value).replace("|", "\\|").replace("\n", " ")


def _markdown_table(frame: pd.DataFrame, include_index: bool = False) -> str:
    """데이터프레임을 Markdown 표로 바꾸고 표 작성 도구 오류를 안내합니다."""
    try:
        return frame.to_markdown(index=include_index)
    except ImportError as error:
        raise ImportError(
            "Markdown 표를 만들려면 tabulate가 필요합니다. "
            "노트북에서 `%pip install tabulate`를 실행하세요."
        ) from error


def _render_report(
    data: pd.DataFrame,
    summary_df: pd.DataFrame,
    signals: list[dict[str, str]],
    source_name: str | Path | None,
    n_samples: int,
    random_state: int,
    title: str | None = None,
    plot_links: list[tuple[str, str]] | None = None,
) -> str:
    """표와 설명을 사용해 번호 없는 Markdown 보고서를 만듭니다."""
    default_name = Path(source_name).stem if source_name else "데이터"
    report_title = title or f"{default_name} 데이터 탐색 보고서"
    sections = [
        f"# {report_title}",
        "## 데이터 구조\n"
        f"- 행 수: **{len(data):,}개**\n"
        f"- 열 수: **{data.shape[1]}개**\n"
        f"- 중복 행: **{summarize_duplicates(data):,}개**",
    ]

    sample_count = min(max(n_samples, 0), len(data))
    if sample_count:
        sample = data.sample(n=sample_count, random_state=random_state)
        sections.append(
            f"## 데이터 미리보기\n\n{_markdown_table(sample, include_index=False)}"
        )

    if not summary_df.empty:
        sections.append(f"## 컬럼별 요약\n\n{_markdown_table(summary_df)}")

    if signals:
        signal_df = pd.DataFrame(signals)
        sections.append(
            "## 확인할 내용\n\n" + _markdown_table(signal_df, include_index=False)
        )

    numeric_summary = summarize_numeric_columns(data)
    if not numeric_summary.empty:
        sections.append(
            "## 수치 통계\n\n" + _markdown_table(numeric_summary, include_index=False)
        )

    outliers = find_iqr_outlier_candidates(data)
    if not outliers.empty:
        sections.append(
            "## IQR 기준 확인 후보\n\n"
            "아래 값은 오류 확정이 아니라 추가로 살펴볼 후보입니다.\n\n"
            + _markdown_table(outliers, include_index=False)
        )

    categorical = summarize_categorical_columns(data)
    if categorical:
        lines = ["## 범주형 값 분포"]
        for column, distribution in categorical.items():
            lines.extend([f"### {column}", _markdown_table(distribution)])
        sections.append("\n\n".join(lines))

    if plot_links:
        lines = ["## 분포 그래프"]
        for label, image_path in plot_links:
            lines.extend([f"### {label}", f"![{label}]({image_path})"])
        sections.append("\n\n".join(lines))

    return "\n\n".join(sections)


def _prepare_plotting():
    """그래프 도구를 불러오고 한글 글꼴 설정을 시도합니다."""
    try:
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise ImportError(
            "그래프를 그리려면 matplotlib가 필요합니다. "
            "노트북에서 `%pip install matplotlib`을 실행하세요."
        ) from error
    try:
        import koreanize_matplotlib  # noqa: F401
    except ImportError:
        pass
    return plt


def _draw_grid(
    columns: list[str],
    series_by_column: dict[str, pd.Series],
    title: str,
    kind_by_column: dict[str, str],
    bins_by_column: dict | None = None,
):
    """컬럼별 분포를 최대 두 열로 배치한 그래프로 만듭니다."""
    if not columns:
        return None

    plt = _prepare_plotting()
    column_count = min(2, len(columns))
    row_count = math.ceil(len(columns) / column_count)
    figure, axes = plt.subplots(
        row_count,
        column_count,
        figsize=(6 * column_count, 4 * row_count),
        squeeze=False,
    )
    bins_by_column = bins_by_column or {}

    for axis, column in zip(axes.flat, columns):
        values = series_by_column[column].dropna()
        if kind_by_column[column] == "bar":
            counts = values.value_counts().sort_index()
            axis.bar(counts.index.astype(str), counts.values, color="#4C78A8")
            axis.set_xlabel("값")
        else:
            axis.hist(
                values,
                bins=bins_by_column.get(column, "auto"),
                color="#4C78A8",
                edgecolor="white",
            )
            axis.set_xlabel("값의 구간")
        axis.set_title(str(column), fontsize=11, pad=10)
        axis.set_ylabel("행 수")
        axis.grid(axis="y", alpha=0.22)

    for axis in list(axes.flat)[len(columns):]:
        axis.set_visible(False)
    figure.suptitle(title, fontsize=14, fontweight="bold", y=0.99)
    figure.tight_layout(rect=(0, 0, 1, 0.95))
    return figure


def _make_distribution_figures(
    data: pd.DataFrame,
    max_categories: int = 12,
    bins_by_column: dict | None = None,
) -> list[tuple[str, str, object]]:
    """표시하거나 Markdown에 첨부할 분포 그래프를 만듭니다."""
    figures = []
    integer_data = data.select_dtypes(include=["integer"])
    integer_data = integer_data.replace([np.inf, -np.inf], np.nan)
    integer_columns = [
        column for column in integer_data.columns
        if integer_data[column].nunique(dropna=True) > 1
    ]
    if integer_columns:
        integer_kinds = {
            column: (
                "bar"
                if integer_data[column].nunique(dropna=True) <= max_categories
                else "hist"
            )
            for column in integer_columns
        }
        figure = _draw_grid(
            integer_columns,
            {column: integer_data[column] for column in integer_columns},
            "정수형 컬럼 분포",
            integer_kinds,
            bins_by_column,
        )
        if figure is not None:
            figures.append(("정수형 컬럼", "integer_distributions.png", figure))

    float_data = data.select_dtypes(include=["floating"])
    float_data = float_data.replace([np.inf, -np.inf], np.nan)
    float_columns = [
        column for column in float_data.columns
        if float_data[column].nunique(dropna=True) > 1
    ]
    if float_columns:
        figure = _draw_grid(
            float_columns,
            {column: float_data[column] for column in float_columns},
            "실수형 컬럼 분포",
            {column: "hist" for column in float_columns},
            bins_by_column,
        )
        if figure is not None:
            figures.append(("실수형 컬럼", "float_distributions.png", figure))

    return figures


def _save_plot_images(
    figures: list[tuple[str, str, object]],
    report_path: Path,
) -> list[tuple[str, str]]:
    """그래프 PNG를 보고서 옆의 전용 폴더에 저장하고 Markdown 링크를 만듭니다."""
    if not figures:
        return []
    assets_dir = report_path.parent / f"{report_path.stem}_assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    links = []

    for label, filename, figure in figures:
        image_path = assets_dir / filename
        figure.savefig(image_path, dpi=160, bbox_inches="tight")
        relative = image_path.relative_to(report_path.parent).as_posix()
        links.append((label, quote(relative, safe="/_-.")))

    return links


def _display_report(markdown_text: str, as_markdown: bool = True) -> None:
    """Jupyter에서는 보고서를 Markdown으로, 그 외에는 텍스트로 출력합니다."""
    if as_markdown:
        try:
            from IPython.display import Markdown, display
            display(Markdown(markdown_text))
            return
        except ImportError:
            pass
    print(markdown_text)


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
    """DataFrame 하나를 분석해 보고서를 표시하고 필요한 파일로 저장합니다.

    Markdown 경로를 지정하면 그래프 PNG와 이미지 링크가 함께 저장됩니다.
    `show_plots`는 그래프의 노트북 화면 표시 여부를 정합니다.
    """
    summary = summarize_columns(df, top_cat=top_cat)
    signals = detect_scan_signals(df, summary, high_null_pct=high_null_pct)
    report_path = Path(save_path) if save_path is not None else None
    figures = (
        _make_distribution_figures(
            df,
            max_categories=max_categories,
            bins_by_column=bins_by_column,
        )
        if show_plots or report_path is not None
        else []
    )

    plot_links = _save_plot_images(figures, report_path) if report_path else []
    report = _render_report(
        df,
        summary,
        signals,
        source_name=source_name,
        n_samples=n_samples,
        random_state=random_state,
        title=title,
        plot_links=plot_links,
    )

    if report_path is not None:
        save_markdown_report(report, report_path)

    # 실행 화면에서는 상대 경로 이미지가 깨지지 않도록 그래프를 아래에서 따로 표시합니다.
    screen_report = _render_report(
        df,
        summary,
        signals,
        source_name=source_name,
        n_samples=n_samples,
        random_state=random_state,
        title=title,
    )
    _display_report(screen_report, as_markdown=as_markdown_display)

    if show_plots and figures:
        plt = _prepare_plotting()
        try:
            from IPython.display import Markdown, display
            display(Markdown("## 분포 그래프"))
            for _, _, figure in figures:
                display(figure)
        except ImportError:
            plt.show()
        finally:
            for _, _, figure in figures:
                plt.close(figure)
    else:
        for _, _, figure in figures:
            _prepare_plotting().close(figure)

    return report


def scan_directory(
    dir_path: str | Path,
    report_dir: str | Path | None = None,
    pattern: str = "*.parquet",
    top_cat: int = 5,
    high_null_pct: float = 20.0,
    n_samples: int = 5,
    random_state: int = 42,
    as_markdown_display: bool = True,
    show_plots: bool = True,
    max_categories: int = 12,
    bins_by_column: dict | None = None,
) -> None:
    """폴더의 Parquet 파일을 각각 분석하고 보고서와 그래프를 저장합니다."""
    folder = Path(dir_path)
    files = list_raw_files(folder, pattern=pattern)
    if not files:
        return

    output_dir = Path(report_dir) if report_dir is not None else None
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)

    for filename in files:
        data = pd.read_parquet(folder / filename)
        report_path = (
            output_dir / f"{Path(filename).stem}_scan.md"
            if output_dir is not None else None
        )
        quick_scan(
            data,
            source_name=filename,
            top_cat=top_cat,
            high_null_pct=high_null_pct,
            n_samples=n_samples,
            random_state=random_state,
            save_path=report_path,
            as_markdown_display=as_markdown_display,
            show_plots=show_plots,
            max_categories=max_categories,
            bins_by_column=bins_by_column,
        )


def explore_data(
    data: pd.DataFrame,
    name: str = "데이터",
    max_categories: int = 12,
    bins_by_column: dict | None = None,
    show_plots: bool = True,
    **scan_options,
) -> str:
    """DataFrame을 간단히 탐색하는 편의 함수입니다."""
    return quick_scan(
        data,
        source_name=name,
        max_categories=max_categories,
        bins_by_column=bins_by_column,
        show_plots=show_plots,
        **scan_options,
    )
