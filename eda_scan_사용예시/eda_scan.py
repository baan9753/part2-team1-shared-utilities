"""데이터 탐색 가이드라인과 구현 방식.

데이터 탐색 가이드라인
보고서는 데이터 구조, 데이터 미리보기, 컬럼별 요약, 수치 통계,
범주형 값 분포, 완전 중복 행, IQR 기준 확인 후보 순서로
구성합니다. 각 섹션 위에는 구분선을 하나 둡니다.

구현 방식
`quick_scan()`은 DataFrame 하나를 분석하고, `scan_directory()`는
폴더의 Parquet 파일을 차례로 분석합니다. 밑줄로 시작하는 내부 함수들이
요약 계산, Markdown 구성과 화면 출력을 각각 처리합니다.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# 외부 라이브러리: 설치 명령은 각 줄의 주석을 참고하세요.
from IPython.display import Markdown, display  # pip install ipython
import numpy as np  # pip install numpy
import pandas as pd  # pip install pandas
import tabulate  # pip install tabulate
from pandas.api import types





def quick_scan(
    df: pd.DataFrame,
    source_name: str | Path | None = None,
    n_samples: int = 5,
    random_state: int = 42,
    title: str | None = None,
    save_path: str | Path | None = None,
    as_markdown_display: bool = True,
) -> str:
    """DataFrame 하나를 분석해 보고서를 표시하고 필요한 파일로 저장합니다.

    `save_path`를 지정하면 Markdown 보고서를 저장합니다.
    """
    analysis = _analyze_data(df, n_samples, random_state)
    report = _render_report(analysis, source_name, title)
    if save_path is not None:
        _save_report(report, save_path)
    _display_report(report, as_markdown_display)
    return report


def scan_directory(
    dir_path: str | Path,
    report_dir: str | Path | None = None,
    pattern: str = "*.parquet",
    n_samples: int = 5,
    random_state: int = 42,
    as_markdown_display: bool = True,
) -> None:
    """폴더의 Parquet 파일을 차례로 분석합니다."""
    folder = Path(dir_path)
    if not folder.exists():
        raise FileNotFoundError(f"폴더를 찾을 수 없습니다: {folder}")
    if not folder.is_dir():
        raise NotADirectoryError(f"폴더 경로가 아닙니다: {folder}")
    files = sorted(folder.glob(pattern), key=lambda path: path.name.lower())
    for path in files:
        if not path.is_file():
            continue
        report_path = None
        if report_dir is not None:
            report_path = Path(report_dir) / f"{path.stem}_scan.md"
        quick_scan(
            pd.read_parquet(path),
            source_name=path.name,
            n_samples=n_samples,
            random_state=random_state,
            save_path=report_path,
            as_markdown_display=as_markdown_display,
        )


@dataclass
class ScanAnalysis:
    """한 번의 스캔에서 계산한 분석 결과를 모아 둡니다."""

    shape: tuple[int, int]
    preview: pd.DataFrame
    column_summary: pd.DataFrame
    numeric_summary: pd.DataFrame
    categorical_summaries: dict[str, pd.DataFrame]
    outlier_summary: pd.DataFrame
    duplicate_count: int
    duplicate_group_row_count: int
    duplicate_examples: pd.DataFrame


def _summarize_duplicates(data):
    """완전히 같은 행의 개수를 반환합니다."""
    return int(data.duplicated().sum())


def _summarize_columns(data):
    """컬럼마다 자료형, 분석 유형, 결측 및 고유값을 정리합니다."""
    rows = []
    row_count = len(data)

    for column in data.columns:
        series = data[column]
        unique_count = int(series.nunique(dropna=True))
        row = {
            "컬럼": column,
            "자료형": str(series.dtype),
            "분석 유형": _classify_column(series.dtype),
            "결측 수": int(series.isna().sum()),
            "결측 비율(%)": (
                round(float(series.isna().mean() * 100), 2) if row_count else 0.0
            ),
            "고유값 수": unique_count,
        }
        rows.append(row)

    return pd.DataFrame(rows)


def _classify_column(dtype):
    """pandas 자료형을 기준으로 분석 유형을 정합니다."""
    if types.is_datetime64_any_dtype(dtype):
        return "날짜·시간형"
    if types.is_bool_dtype(dtype) or isinstance(dtype, pd.CategoricalDtype):
        return "범주형"
    if types.is_integer_dtype(dtype):
        return "수치형 · 이산형"
    if types.is_float_dtype(dtype):
        return "수치형 · 연속형"
    if types.is_string_dtype(dtype):
        return "범주형"
    return "기타"


def _summarize_numeric_columns(data):
    """수치형 컬럼의 주요 통계와 0의 비율을 계산합니다."""
    numeric = data.select_dtypes(include="number").replace([np.inf, -np.inf], np.nan)
    if numeric.empty:
        return pd.DataFrame()

    result = numeric.describe().T
    result.insert(0, "컬럼", result.index.astype(str))
    result["0 비율(%)"] = (numeric.eq(0).mean() * 100).round(2)
    result.index.name = None
    return result.reset_index(drop=True)


def _find_iqr_outlier_candidates(data):
    """IQR 기준으로 추가 확인이 필요한 값의 개수와 경계를 계산합니다."""
    numeric = data.select_dtypes(include="number").replace([np.inf, -np.inf], np.nan)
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
        rows.append(
            {
                "컬럼": str(column),
                "확인 하한": lower,
                "확인 상한": upper,
                "후보 수": int(candidates.sum()),
                "후보 비율(%)": round(float(candidates.mean() * 100), 2),
                "관측 최솟값": values.min(),
                "관측 최댓값": values.max(),
            }
        )

    return pd.DataFrame(rows)


def _summarize_categorical_columns(
    data,
    max_unique=20,
):
    """고유값 종류가 적은 문자·범주형 컬럼의 빈도와 비율을 계산합니다."""
    categorical = data.select_dtypes(include=["object", "string", "category", "bool"])
    summaries = {}

    for column in categorical.columns:
        if data[column].nunique(dropna=False) > max_unique:
            continue
        counts = data[column].value_counts(dropna=False)
        distribution = counts.rename_axis("값").reset_index(name="건수")
        distribution["값"] = distribution["값"].map(
            lambda value: (
                "(결측)"
                if isinstance(pd.isna(value), (bool, np.bool_)) and pd.isna(value)
                else value
            )
        )
        distribution["비율(%)"] = (
            (distribution["건수"] / len(data) * 100).round(2) if len(data) else 0.0
        )
        summaries[str(column)] = distribution[["값", "건수", "비율(%)"]]

    return summaries


def _analyze_data(data, n_samples, random_state):
    """입력 DataFrame에서 모든 요약 지표를 계산합니다."""
    sample_count = min(max(n_samples, 0), len(data))
    preview = data.head(0)
    if sample_count:
        preview = data.sample(n=sample_count, random_state=random_state)

    column_summary = _summarize_columns(data)
    numeric_summary = _summarize_numeric_columns(data)
    categorical_summaries = _summarize_categorical_columns(data)
    outlier_summary = _find_iqr_outlier_candidates(data)
    duplicate_count = _summarize_duplicates(data)
    duplicate_mask = data.duplicated(keep=False)
    duplicate_group_row_count = int(duplicate_mask.sum())
    example_count = max(n_samples, 0)
    duplicate_examples = data.loc[duplicate_mask].head(example_count)
    return ScanAnalysis(
        shape=data.shape,
        preview=preview,
        column_summary=column_summary,
        numeric_summary=numeric_summary,
        categorical_summaries=categorical_summaries,
        outlier_summary=outlier_summary,
        duplicate_count=duplicate_count,
        duplicate_group_row_count=duplicate_group_row_count,
        duplicate_examples=duplicate_examples,
    )


def _save_report(report, save_path):
    path = Path(save_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf-8")


def _display_report(report, as_markdown):
    if as_markdown:
        display(Markdown(report))
    else:
        print(report)


def _markdown_table(frame, include_index=False):
    """데이터프레임을 Markdown 표로 바꾸고 표 작성 도구 오류를 안내합니다."""
    return frame.to_markdown(index=include_index)


def _render_categorical_section(summaries):
    """범주형 컬럼별 빈도표를 Markdown 섹션으로 만듭니다."""
    lines = ["## 범주형 값 분포"]
    for column, distribution in summaries.items():
        lines.extend(
            [
                f"### {column}",
                _markdown_table(distribution, include_index=False),
            ]
        )
    return "\n\n".join(lines)


def _render_duplicate_section(analysis):
    """중복 행 개수와 예시를 Markdown 섹션으로 만듭니다."""
    lines = [
        "## 완전 중복 행 개수와 중복 예시",
        f"- 원본 행을 제외한 중복 행: **{analysis.duplicate_count:,}개**",
        f"- 중복 그룹에 포함된 전체 행: **{analysis.duplicate_group_row_count:,}개**",
    ]
    if analysis.duplicate_group_row_count and not analysis.duplicate_examples.empty:
        lines.extend(
            [
                "",
                "아래는 중복 그룹에 포함된 행의 일부입니다.",
                _markdown_table(analysis.duplicate_examples, include_index=False),
            ]
        )
    elif not analysis.duplicate_group_row_count:
        lines.append("- 완전히 같은 행이 없습니다.")
    return "\n".join(lines)


def _render_report(analysis, source_name, title):
    """분석 결과를 Markdown 보고서로 구성합니다."""
    assert isinstance(analysis, ScanAnalysis)
    name = Path(source_name).stem if source_name else "데이터"
    report_title = title or f"{name} 데이터 탐색 보고서"
    row_count, column_count = analysis.shape
    sections = [
        f"# {report_title}",
        "## 데이터 구조\n"
        f"- 행 수: **{row_count:,}개**\n- 열 수: **{column_count}개**",
    ]

    if len(analysis.preview):
        sections.append(
            "## 데이터 미리보기\n\n" + _markdown_table(analysis.preview)
        )
    if not analysis.column_summary.empty:
        sections.append("## 컬럼별 요약\n\n" + _markdown_table(analysis.column_summary))
    if not analysis.numeric_summary.empty:
        sections.append(
            "## 수치 통계\n\n"
            + _markdown_table(analysis.numeric_summary, include_index=False)
        )
    if analysis.categorical_summaries:
        sections.append(_render_categorical_section(analysis.categorical_summaries))
    sections.append(_render_duplicate_section(analysis))
    if not analysis.outlier_summary.empty:
        sections.append(
            "## IQR 기준 확인 후보\n\n"
            "아래 값은 오류 확정이 아니라 추가로 살펴볼 후보입니다.\n\n"
            + _markdown_table(analysis.outlier_summary, include_index=False)
        )
    return "\n\n---\n\n".join(sections)
