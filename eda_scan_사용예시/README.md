# EDA 데이터 스캔 도구 사용법

이 폴더에는 표 데이터를 간단히 살펴보고 Markdown 보고서를 만드는 도구와 예시 노트북이 들어 있습니다.

## 파일 설명

- `eda_scan.py`: 결측값, 중복, 수치 통계, 범주형 빈도와 IQR 확인 후보를 정리하는 파이썬 도구입니다.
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
%pip install pandas pyarrow tabulate
```

`pandas`는 표 데이터를 다루고, `pyarrow`는 Parquet 파일을 읽고, `tabulate`는 분석 결과를 Markdown 표로 바꿉니다.

## Parquet과 CSV

- **CSV (`.csv`)**: 표 데이터를 한 줄씩 저장하는 보편적인 파일입니다. 스프레드시트나 메모장으로 열기 쉽습니다.
- **Parquet (`.parquet`)**: 분석에 효율적이도록 저장하는 표 파일입니다. 큰 데이터에서 유용하며 일반 메모장으로 읽기 어렵습니다.

보고서는 다음 순서로 구성됩니다. 제목에는 번호를 붙이지 않습니다.

- 데이터 구조
- 데이터 미리보기
- 컬럼별 요약: 자료형, 결측 수와 비율, 고유값 수
- 수치 통계
- 범주형 값 분포: 실제 값, 건수, 비율
- 완전 중복 행 개수와 중복 예시
- IQR 기준 확인 후보

완전 중복 행은 원본을 제외한 반복 행 수와 중복 그룹에 포함된 행 수를 함께 보여주고, 일부 행을 예시로 표시합니다.

`quick_scan()`의 `save_path` 또는 `scan_directory()`의 `report_dir`을 지정하면 Markdown 보고서를 저장합니다.

`scan_directory()`는 Parquet 파일을 폴더 단위로 읽습니다. CSV는 `pd.read_csv()`로 불러온 뒤 `quick_scan()`에 전달하세요.

## 경로 바꾸기

```python
DATA_DIR = Path("./내_데이터_폴더")
REPORT_DIR = Path("./내_보고서_폴더")
```

`DATA_DIR`에는 Parquet 파일이 들어 있는 폴더를, `REPORT_DIR`에는 보고서를 저장할 폴더를 적습니다. `./`는 노트북이 있는 폴더를 기준으로 합니다. 저장 폴더는 자동으로 만들어집니다. IQR 후보는 추가 점검을 위한 참고입니다.
