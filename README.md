# Part 2 · 1팀 공용 유틸리티

MySQL에서 데이터를 내보내고, 스키마 간에 테이블을 옮기고, 표 데이터를 탐색할 때 쓰는 팀 공용 도구입니다.

## 파일별 기능

| 파일 | 하는 일 |
| --- | --- |
| [sql_to_csv.ipynb](sql_to_csv.ipynb) | MySQL의 기본 테이블마다 최대 **1,000행**을 CSV로 저장합니다. 데이터를 일부만 뽑아 Excel에서 빠르게 살펴볼 때 사용합니다. |
| [sql_to_parquet.ipynb](sql_to_parquet.ipynb) | MySQL의 기본 테이블마다 **전체 행**을 Parquet 파일로 저장합니다. 테이블을 한 번에 메모리로 읽으므로 큰 테이블을 내보낼 때는 메모리 여유를 확인하세요. |
| [change_schema_name.ipynb](change_schema_name.ipynb) | 기존 MySQL 스키마의 기본 테이블을 새 스키마로 이동합니다. 기존 스키마는 남으며, 뷰와 저장 프로시저는 이동 대상에서 제외됩니다. |
| [eda_scan.py](eda_scan_사용예시/eda_scan.py) | 행·열 개수, 컬럼별 자료형과 분석 유형, 결측, 수치 통계, 범주형 빈도, 중복 행, IQR 기준 확인 후보를 정리합니다. `quick_scan()`은 표 하나를, `scan_directory()`는 폴더의 Parquet 파일을 분석합니다. |
| [eda_job_platform.ipynb](eda_scan_사용예시/eda_job_platform.ipynb) | EDA 예시 노트북입니다. Parquet 폴더, Parquet 파일 하나, CSV 파일 하나를 분석하고 Markdown 보고서를 저장하는 방법을 보여줍니다. |
| [EDA 사용법 README](eda_scan_사용예시/README.md) | EDA 도구 설치 방법, CSV와 Parquet의 차이, 입력 및 저장 경로 설정을 설명합니다. |

## 시작하기

1. Jupyter에서 필요한 노트북을 열고 위에서부터 셀을 실행합니다.
2. MySQL 도구는 설정 셀에 접속 정보와 스키마 이름을 입력합니다. 실제 비밀번호가 들어간 노트북은 공개 저장소에 올리지 마세요.
3. EDA 예시를 실행할 때는 `eda_scan.py`와 예시 노트북을 같은 폴더에 두고, `DATA_DIR`을 데이터 폴더로 바꿉니다.
