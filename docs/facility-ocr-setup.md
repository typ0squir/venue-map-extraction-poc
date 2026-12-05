# 시설명 OCR 실행 설정

2026-12-05. CEATEC 라운지처럼 번호와 닫힌 테두리가 있는 시설은 기하 정보만으로 부스와 구분하기 어렵다. 선택적으로 설치한 로컬 문자 인식기로 완전한 `ラウンジ` 또는 `lounge` 행을 확인한다. 원본 컬러·확대 후 이진화 두 판독이 같은 단어이고 각각 평균 신뢰도 0.94 이상, 최소 문자 신뢰도 0.8 이상일 때만 제외한다. 부분 일치·유사 단어·행사명·좌표는 사용하지 않는다.

업체명·부스 번호를 추출해 편집기에 연결하는 일반 OCR 기능은 아직 미구현이다. 현재 모델은 일본어와 라틴 문자용이며, 다른 언어의 시설명·여러 줄로 나뉜 표기·큰 시설·복잡한 도형까지 처리하지 않는다. 시설명과 같은 이름의 업체도 있을 수 있으므로 독립 검수와 별도 평가가 필요하다.

## 설치와 검증

프로젝트 루트에서 기존 가상환경에 설치한다.

```powershell
.venv\Scripts\python -m pip install -r requirements-ocr.txt
.venv\Scripts\python scripts/setup_facility_ocr.py
.venv\Scripts\python scripts/setup_facility_ocr.py --verify-only
.venv\Scripts\python scripts/export_data.py --input <지도 이미지> --output-dir outputs/ocr-example
```

설치 스크립트를 명시적으로 실행할 때만 모델을 내려받는다. 추출 중에는 다운로드하지 않으며 이미지와 인식 결과도 외부로 보내지 않는다. 기본 모델 경로는 `data/models/japan_PP-OCRv4_rec_mobile.onnx`이고 `VENUE_OCR_MODEL` 환경변수로 같은 해시의 로컬 파일을 지정할 수 있다. 약 9.75 MB의 가중치는 Git에서 제외한다.

런타임 또는 모델이 없으면 도형을 유지하고 출력 JSON의 `diagnostics.facilityOcr.status`에 `runtime_missing` 또는 `model_missing`을 남긴다. 이 상태에서는 라운지 제거 개선이 적용되지 않는다. 설치 후 새 추출 프로세스를 실행한다. 모델 해시가 다르면 검증 오류로 중단한다. 정상 상태는 `enabled`이며 모델 SHA-256·런타임 버전·CPU 실행 제공자를 함께 기록한다.

## 고정 자산

[매니페스트](../data/models/manifest.json)에 정확한 다운로드 URL, 바이트 수, SHA-256을 보존했다. 모델은 Baidu/PaddleOCR의 일본어 PP-OCRv4 인식기를 RapidAI/RapidOCR가 ONNX로 변환한 것이다. [공식 모델 레지스트리](https://github.com/RapidAI/RapidOCR/blob/main/python/rapidocr/default_models.yaml), [공식 라이선스 안내](https://rapidai.github.io/RapidOCRDocs/main/en/model_licenses/)를 근거로 Apache-2.0 출처를 기록한다.

- 런타임: `onnxruntime==1.32.0`, CPU, intra/inter 스레드 각각 1개.
- 모델: `japan_PP-OCRv4_rec_mobile.onnx`, 고정 배포 태그 `v3.10.0`.
- SHA-256: `e1075a67dba758ecfc7ebc78a10ae61c95ac8fb66a9c86fab5541e33f085cb7a`.
- 입력: 높이 32, 비율 유지 가변 폭, BGR 정규화, 모델 내장 문자 사전, greedy CTC 해독.

이번 개발 평가에서는 기존 NumPy·OpenCV를 공유하는 `outputs/ocr-runtime` 가상환경에 ONNX Runtime만 추가했다. 기존 Python 전역 패키지는 바꾸지 않았다. 전체 평가 결과와 제한은 [개선 보고서](foodweek-precision-recovery.md)에 기록한다.
