# EDA 데이터 스캔 도구 사용법

이 폴더에는 표 데이터를 간단히 살펴보고 Markdown 보고서를 만드는 도구와 예시 노트북이 들어 있습니다.

## 파일 설명

- `eda_scan.py`: 결측값, 중복, 수치 통계, 범주형 빈도, IQR 이상치 후보와 그래프를 만드는 파이썬 도구입니다.
- `eda_job_platform.ipynb`: 초보자가 순서대로 따라 실행할 수 있는 Jupyter 노트북입니다.

두 파일은 같은 폴더에 두세요. 노트북이 `eda_scan.py`를 불러오기 때문입니다.

## 시작하기

1. 이 폴더를 컴퓨터에 다운로드하고 압축을 풉니다.
2. Anaconda Navigator에서 Jupyter Notebook 또는 JupyterLab을 엽니다.
3. 이 폴더로 이동해 `eda_job_platform.ipynb`를 엽니다.
4. 셀을 위에서부터 차례대로 클릭하고 `Shift + Enter`를 누릅니다.
5. 노트북의 `DATA_DIR`을 내 Parquet 파일이 들어 있는 폴더로 바꿉니다.

## 필요한 도구 설치

노트북의 설치 셀에서 아래 명령을 한 번 실행합니다.

```python
%pip install pandas pyarrow matplotlib koreanize-matplotlib tabulate
```

`pandas`는 표 데이터를 다루고 `pyarrow`는 Parquet 파일을 읽습니다. `matplotlib`는 그래프를 그리고, `koreanize-matplotlib`는 그래프에 한글 글꼴을 적용하며, `tabulate`는 상세 통계 표를 Markdown으로 보여주는 데 사용됩니다.

## Parquet과 CSV

- **CSV (`.csv`)**: 표 데이터를 한 줄씩 저장하는 보편적인 파일입니다. 스프레드시트나 메모장으로 열기 쉽습니다.
- **Parquet (`.parquet`)**: 분석에 효율적이도록 저장하는 표 파일입니다. 큰 데이터에서 유용하며 일반 메모장으로 읽기 어렵습니다.

`quick_scan()`과 `scan_directory()`는 기본 요약에 더해 수치 통계, 0 비율, IQR 이상치 후보, 범주형 빈도를 Markdown 보고서에 포함합니다. 그래프는 `분포 그래프` 아래에 `이산형 수치 컬럼`과 `연속형 수치 컬럼` 제목으로 나누어 표시합니다. `quick_scan()`은 그래프도 기본 표시합니다. `scan_directory()`는 여러 파일의 그래프가 한꺼번에 많이 생기지 않도록 기본적으로 숨기며, `show_plots=True`를 추가하면 그래프를 표시합니다. 이 함수는 현재 Parquet 파일용입니다. CSV는 `pd.read_csv()`로 읽어 `quick_scan()` 또는 `explore_data()`에 전달하면 됩니다.

그래프는 Jupyter에서 실행한 셀 바로 아래에 표시됩니다. GitHub의 노트북 미리보기에서는 코드만 보이고 셀이 실행되지 않으므로, 그래프를 확인하려면 노트북을 Jupyter에서 열어 셀을 실행하세요.

## 경로 바꾸기

```python
DATA_DIR = Path("./내_데이터_폴더")
REPORT_DIR = Path("./내_보고서_폴더")
```

`DATA_DIR`에는 Parquet 파일이 들어 있는 폴더를, `REPORT_DIR`에는 보고서를 저장할 폴더를 적습니다. `./`는 노트북이 있는 폴더를 기준으로 합니다. 실행 후 각 파일의 기본 요약과 수치 통계, 0 비율, IQR 이상치 후보, 범주형 빈도가 포함된 Markdown 보고서가 저장됩니다. 저장 폴더가 없으면 자동으로 만들어집니다. 이상치 후보는 오류 확정이 아니라 추가 점검을 위한 참고입니다.
