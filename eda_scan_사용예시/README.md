# EDA 데이터 스캔 도구 사용법

`eda_scan.py`와 초보자용 예시 노트북을 한 폴더에 모았습니다. 두 파일을 같은 폴더에 둬야 노트북이 도구를 불러올 수 있습니다.

## 시작하기
1. 이 폴더를 내려받아 압축을 풉니다.
2. Anaconda Navigator에서 Jupyter Notebook 또는 JupyterLab을 엽니다.
3. `03_eda_job_platform.ipynb`를 열고 셀을 위부터 하나씩 클릭해 `Shift + Enter`를 누릅니다.
4. 노트북의 `DATA_DIR`을 내 Parquet 파일 폴더 경로로 바꿉니다.

설치 셀은 처음 한 번 실행합니다: `%pip install pandas pyarrow`

## CSV와 Parquet
- CSV (`.csv`)는 여러 프로그램에서 쉽게 열 수 있는 일반적인 표 형식입니다.
- Parquet (`.parquet`)는 분석에 효율적이며 큰 데이터를 다룰 때 자주 쓰는 형식입니다.

`scan_directory()`는 Parquet 파일용입니다. CSV는 `pd.read_csv()`로 읽고 `quick_scan()`에 전달해 요약할 수 있습니다.

`DATA_DIR`은 입력 데이터 폴더, `REPORT_DIR`은 Markdown 보고서가 저장될 폴더입니다. 보고서 폴더는 실행 중 자동으로 만들어집니다.
