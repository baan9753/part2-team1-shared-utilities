# 전체 처리 알고리즘:
# 입력 DataFrame 또는 Parquet 파일을 읽고, 컬럼 요약·수치 통계·범주형 빈도·중복·IQR 신호를 계산한다.
# 정수형 이산값은 고유값 수에 따라 막대그래프 또는 FD 구간 히스토그램으로 만들고, 실수형은 바이올린 플롯으로 만든다.
# 번호 없는 섹션 순서로 Markdown 보고서를 조립하고, 저장 경로가 있으면 그래프 PNG와 상대 경로 링크를 함께 기록한다.
# 화면 출력은 보고서 섹션 순서를 따르며, 그래프를 분포 그래프 위치에 삽입한 뒤 나머지 섹션을 계속 표시한다.

"""초보자도 빠르게 사용할 수 있는 데이터 탐색(EDA) 도구.

`quick_scan()`은 DataFrame 하나를 분석하고, `scan_directory()`는 폴더 안의
Parquet 파일을 차례로 분석합니다. Markdown 보고서에는 표와 그래프 이미지가
포함되며, Jupyter에서는 그래프도 셀 출력에 표시됩니다.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd


@dataclass
class ScanAnalysis:
    """한 번의 스캔에서 계산한 분석 결과를 모아 둡니다."""

    column_summary: pd.DataFrame
    numeric_summary: pd.DataFrame
    categorical_summaries: dict[str, pd.DataFrame]
    outlier_summary: pd.DataFrame
    signals: list[dict[str, str]]
    duplicate_count: int
    duplicate_group_row_count: int
    duplicate_examples: pd.DataFrame


PlotFigure = tuple[str, str, str, object]
PlotLink = tuple[str, str, str]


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


def summarize_columns(data: pd.DataFrame) -> pd.DataFrame:
    """컬럼마다 자료형, 결측 수·비율, 고유값 수를 정리합니다."""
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
        }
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
        distribution = counts.rename_axis("값").reset_index(name="건수")
        distribution["값"] = distribution["값"].map(
            lambda value: "(결측)"
            if isinstance(pd.isna(value), (bool, np.bool_)) and pd.isna(value)
            else value
        )
        distribution["비율(%)"] = (
            (distribution["건수"] / len(data) * 100).round(2)
            if len(data) else 0.0
        )
        summaries[str(column)] = distribution[["값", "건수", "비율(%)"]]

    return summaries


def detect_scan_signals(
    data: pd.DataFrame,
    summary_df: pd.DataFrame,
    high_null_pct: float = 20.0,
    outliers: pd.DataFrame | None = None,
    duplicate_count: int | None = None,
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

    if duplicate_count is None:
        duplicate_count = summarize_duplicates(data)
    if duplicate_count:
        signals.append({
            "컬럼": "완전 중복 행",
            "내용": f"원본 행을 제외한 중복 행 {duplicate_count:,}개",
        })

    if outliers is not None and not outliers.empty:
        for _, row in outliers.iterrows():
            count = int(row["후보 수"])
            if count:
                signals.append({
                    "컬럼": str(row["컬럼"]),
                    "내용": f"IQR 기준 확인 후보 {count:,}개",
                })
    return signals


def _analyze_data(
    data: pd.DataFrame,
    high_null_pct: float,
    n_samples: int,
) -> ScanAnalysis:
    """입력 DataFrame에서 모든 요약 지표를 계산합니다."""
    column_summary = summarize_columns(data)
    numeric_summary = summarize_numeric_columns(data)
    categorical_summaries = summarize_categorical_columns(data)
    outlier_summary = find_iqr_outlier_candidates(data)
    duplicate_count = summarize_duplicates(data)
    duplicate_mask = data.duplicated(keep=False)
    duplicate_group_row_count = int(duplicate_mask.sum())
    example_count = max(n_samples, 0)
    duplicate_examples = data.loc[duplicate_mask].head(example_count)
    signals = detect_scan_signals(
        data,
        column_summary,
        high_null_pct=high_null_pct,
        outliers=outlier_summary,
        duplicate_count=duplicate_count,
    )
    return ScanAnalysis(
        column_summary=column_summary,
        numeric_summary=numeric_summary,
        categorical_summaries=categorical_summaries,
        outlier_summary=outlier_summary,
        signals=signals,
        duplicate_count=duplicate_count,
        duplicate_group_row_count=duplicate_group_row_count,
        duplicate_examples=duplicate_examples,
    )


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
    analysis: ScanAnalysis,
    source_name: str | Path | None,
    n_samples: int,
    random_state: int,
    title: str | None = None,
    plot_links: list[PlotLink] | None = None,
) -> str:
    """이미 계산된 분석 결과를 정해진 순서의 Markdown으로 렌더링합니다."""
    default_name = Path(source_name).stem if source_name else "데이터"
    report_title = title or f"{default_name} 데이터 탐색 보고서"
    sections = [
        f"# {report_title}",
        "## 데이터 구조\n"
        f"- 행 수: **{len(data):,}개**\n"
        f"- 열 수: **{data.shape[1]}개**",
    ]

    sample_count = min(max(n_samples, 0), len(data))
    if sample_count:
        sample = data.sample(n=sample_count, random_state=random_state)
        sections.append(
            f"## 데이터 미리보기\n\n{_markdown_table(sample, include_index=False)}"
        )

    if not analysis.column_summary.empty:
        sections.append(
            "## 컬럼별 요약\n\n" + _markdown_table(analysis.column_summary)
        )

    if not analysis.numeric_summary.empty:
        sections.append(
            "## 수치 통계\n\n"
            + _markdown_table(analysis.numeric_summary, include_index=False)
        )

    if analysis.categorical_summaries:
        lines = ["## 범주형 값 분포"]
        for column, distribution in analysis.categorical_summaries.items():
            lines.extend([f"### {column}", _markdown_table(distribution, include_index=False)])
        sections.append("\n\n".join(lines))

    if plot_links:
        lines = ["## 분포 그래프"]
        current_group = None
        for group, column, image_path in plot_links:
            if group != current_group:
                lines.append(f"### {group}")
                current_group = group
            lines.append(f"![{column}]({image_path})")
        sections.append("\n\n".join(lines))

    duplicate_section = [
        "## 완전 중복 행 개수와 중복 예시",
        f"- 원본 행을 제외한 중복 행: **{analysis.duplicate_count:,}개**",
        f"- 중복 그룹에 포함된 전체 행: **{analysis.duplicate_group_row_count:,}개**",
    ]
    if analysis.duplicate_group_row_count and not analysis.duplicate_examples.empty:
        duplicate_section.extend([
            "",
            "아래는 중복 그룹에 포함된 행의 일부입니다.",
            _markdown_table(analysis.duplicate_examples, include_index=False),
        ])
    elif not analysis.duplicate_group_row_count:
        duplicate_section.append("- 완전히 같은 행이 없습니다.")
    sections.append("\n".join(duplicate_section))

    if not analysis.outlier_summary.empty:
        sections.append(
            "## IQR 기준 확인 후보\n\n"
            "아래 값은 오류 확정이 아니라 추가로 살펴볼 후보입니다.\n\n"
            + _markdown_table(analysis.outlier_summary, include_index=False)
        )

    if analysis.signals:
        signal_df = pd.DataFrame(analysis.signals)
        confirmation = _markdown_table(signal_df, include_index=False)
    else:
        confirmation = "추가로 확인할 내용이 없습니다."
    sections.append(f"## 확인할 내용\n\n{confirmation}")

    if len(sections) == 1:
        return sections[0]
    return sections[0] + "\n\n---\n\n" + "\n\n---\n\n".join(sections[1:])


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


def _draw_single_plot(
    series: pd.Series,
    column: str,
    kind: str,
    bins: int | str | None = None,
):
    """컬럼 하나의 분포 그래프를 만듭니다."""
    if kind not in {"bar", "hist", "violin"}:
        raise ValueError(f"지원하지 않는 그래프 종류입니다: {kind}")

    plt = _prepare_plotting()
    figure, axis = plt.subplots(figsize=(7, 4.5))
    values = series.dropna()

    if kind == "bar":
        counts = values.value_counts().sort_index()
        labels = [
            f"{value:,}" if isinstance(value, (int, np.integer)) else str(value)
            for value in counts.index
        ]
        positions = np.arange(len(labels))
        axis.bar(positions, counts.values, color="#4C78A8")
        axis.set_xticks(positions, labels)
        if any(len(label) > 4 for label in labels):
            axis.tick_params(axis="x", labelrotation=35)
            for tick in axis.get_xticklabels():
                tick.set_horizontalalignment("right")
        axis.set_xlabel("값")
        axis.set_ylabel("행 수")
        axis.grid(axis="y", alpha=0.22)
    elif kind == "hist":
        if bins is None:
            edges = np.histogram_bin_edges(values.to_numpy(), bins="fd")
            if len(edges) < 3:
                bin_count = min(30, max(5, math.ceil(math.sqrt(len(values)))))
                edges = np.linspace(values.min(), values.max(), bin_count + 1)
            elif len(edges) > 41:
                edges = np.linspace(values.min(), values.max(), 41)
            bins = edges
        axis.hist(values, bins=bins, color="#4C78A8", edgecolor="white")
        axis.set_xlabel("값의 구간")
        axis.set_ylabel("행 수")
        axis.grid(axis="y", alpha=0.22)
    else:
        axis.violinplot(values.to_numpy(dtype=float), showmedians=True)
        axis.set_xticks([])
        axis.set_ylabel("값")
        axis.grid(axis="y", alpha=0.22)

    axis.set_title(str(column), fontsize=12, pad=10)
    figure.tight_layout()
    return figure


def _classify_discrete_columns(
    data: pd.DataFrame,
    max_categories: int,
) -> tuple[pd.DataFrame, list, list]:
    """정수형 컬럼을 막대그래프 대상과 히스토그램 대상으로 나눕니다."""
    integer_data = data.select_dtypes(include=["integer"])
    integer_data = integer_data.replace([np.inf, -np.inf], np.nan)
    discrete_columns = [
        column for column in integer_data.columns
        if integer_data[column].nunique(dropna=True) > 1
    ]
    bar_columns = [
        column for column in discrete_columns
        if integer_data[column].nunique(dropna=True) <= max_categories
    ]
    histogram_columns = [
        column for column in discrete_columns
        if integer_data[column].nunique(dropna=True) > max_categories
    ]
    return integer_data, bar_columns, histogram_columns


def _make_distribution_figures(
    data: pd.DataFrame,
    max_categories: int = 12,
    bins_by_column: dict | None = None,
) -> list[PlotFigure]:
    """컬럼 유형을 분류한 뒤 컬럼마다 그래프 하나씩 생성합니다."""
    figures = []
    integer_data, bar_columns, histogram_columns = _classify_discrete_columns(
        data, max_categories
    )

    for index, column in enumerate(bar_columns, start=1):
        figure = _draw_single_plot(integer_data[column], column, "bar")
        figures.append((
            "이산형 값별 빈도",
            str(column),
            f"discrete_value_counts_{index:03d}.png",
            figure,
        ))

    bins_by_column = bins_by_column or {}
    for index, column in enumerate(histogram_columns, start=1):
        figure = _draw_single_plot(
            integer_data[column],
            column,
            "hist",
            bins=bins_by_column.get(column),
        )
        figures.append((
            "이산형 구간별 분포",
            str(column),
            f"discrete_histograms_{index:03d}.png",
            figure,
        ))

    float_data = data.select_dtypes(include=["floating"])
    float_data = float_data.replace([np.inf, -np.inf], np.nan)
    float_columns = [
        column for column in float_data.columns
        if float_data[column].nunique(dropna=True) > 1
    ]
    for index, column in enumerate(float_columns, start=1):
        figure = _draw_single_plot(float_data[column], column, "violin")
        figures.append((
            "연속형 바이올린 플롯",
            str(column),
            f"continuous_violins_{index:03d}.png",
            figure,
        ))

    return figures


def _save_plot_images(
    figures: list[PlotFigure],
    report_path: Path,
) -> list[PlotLink]:
    """그래프 PNG를 보고서 옆의 전용 폴더에 저장하고 Markdown 링크를 만듭니다."""
    if not figures:
        return []
    assets_dir = report_path.parent / f"{report_path.stem}_assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    links = []

    for group, column, filename, figure in figures:
        image_path = assets_dir / filename
        figure.savefig(image_path, dpi=160, bbox_inches="tight")
        relative = image_path.relative_to(report_path.parent).as_posix()
        links.append((group, column, quote(relative, safe="/_-.")))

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


def _display_report_with_plots(
    markdown_text: str,
    figures: list[PlotFigure],
    show_plots: bool,
    as_markdown: bool = True,
) -> None:
    """보고서 구역을 순서대로 표시하고 그래프를 중복 행 분석 전에 끼웁니다."""
    sections = re.split(r"(?m)(?=^## )", markdown_text)
    plots_displayed = False

    def display_separator() -> None:
        if as_markdown:
            try:
                from IPython.display import Markdown, display
                display(Markdown("---"))
                return
            except ImportError:
                pass
        print("────────────────────────────────────────")

    for section in sections:
        section = section.strip()
        if not section:
            continue

        is_graph_insertion_point = (
            show_plots
            and figures
            and section.startswith("## 완전 중복 행 개수와 중복 예시")
        )
        if is_graph_insertion_point:
            plt = _prepare_plotting()
            current_group = None
            try:
                from IPython.display import Markdown, display
                use_ipython_display = True
            except ImportError:
                use_ipython_display = False

            if as_markdown and use_ipython_display:
                display(Markdown("## 분포 그래프"))
            else:
                print("분포 그래프")

            try:
                for group, _, _, figure in figures:
                    if group != current_group:
                        if as_markdown and use_ipython_display:
                            display(Markdown(f"### {group}"))
                        else:
                            print(group)
                        current_group = group

                    if use_ipython_display:
                        display(figure)
                    else:
                        figure.show()
            finally:
                for _, _, _, figure in figures:
                    plt.close(figure)
            plots_displayed = True

            display_separator()

        _display_report(section, as_markdown=as_markdown)

    if not plots_displayed and figures:
        plt = _prepare_plotting()
        for _, _, _, figure in figures:
            plt.close(figure)


def quick_scan(
    df: pd.DataFrame,
    source_name: str | Path | None = None,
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
    analysis = _analyze_data(
        df,
        high_null_pct=high_null_pct,
        n_samples=n_samples,
    )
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
        analysis,
        source_name=source_name,
        n_samples=n_samples,
        random_state=random_state,
        title=title,
        plot_links=plot_links,
    )

    if report_path is not None:
        save_markdown_report(report, report_path)

    # 저장 보고서와 같은 순서로 구역을 출력하고, 그래프를 중복 분석 앞에 배치합니다.
    screen_report = _render_report(
        df,
        analysis,
        source_name=source_name,
        n_samples=n_samples,
        random_state=random_state,
        title=title,
    )
    _display_report_with_plots(
        screen_report,
        figures,
        show_plots=show_plots,
        as_markdown=as_markdown_display,
    )

    return report


def scan_directory(
    dir_path: str | Path,
    report_dir: str | Path | None = None,
    pattern: str = "*.parquet",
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
            high_null_pct=high_null_pct,
            n_samples=n_samples,
            random_state=random_state,
            save_path=report_path,
            as_markdown_display=as_markdown_display,
            show_plots=show_plots,
            max_categories=max_categories,
            bins_by_column=bins_by_column,
        )


