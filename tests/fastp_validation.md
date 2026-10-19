# fastp 구현 및 검증 (2026-10-18)

- 구현: `nodes/fastp.py`, 등록: `nodes/registry.py`, 검증: `tests/test_standalone_fastp.py`.
- 실행 파일: 설치된 `bulk_rna_seq/bin/fastp` 1.3.6. Bioconda 패키지 이름은 `fastp`, 조회 시 최신 버전은 1.4.0 ([패키지 API](https://api.anaconda.org/package/bioconda/fastp)). 설치 및 Conda 환경/YAML 변경 없음. `DEFAULT_TOOL_ENV_MAPPINGS`의 `fastp -> bulk_rna_seq`는 이미 있어 유지함.
- `fastp --help`의 전체 옵션 확인. 하위 명령은 없음. 품질·길이 필터, 어댑터 검출, correction, quality cutting 및 threads를 위젯으로 제공. 기본값은 설치된 도구의 기본값이며 threads는 3. 나머지 옵션은 `extra_command`로 전달. 파일 경로 포트를 대체하거나 파일 출력을 우회하는 입력/출력/stream/split 옵션은 구체적인 오류로 거부함.
- 기존 테스트의 `Fastp`, `read1`, `output_dir`, `read2` 호출 순서와 네 출력의 R1/R2/JSON/HTML 순서 유지. 모든 출력은 절대 경로 STRING. 여러 샘플은 쉼표 구분, 단일 입력의 read2 자리는 빈 문자열. 파일/폴더/목록, 별도 mate 폴더 및 단일/페어 혼합 지원. 첫 점 이전의 sample id를 유지하고 충돌 시 오류.

## 데이터와 비교

공식 [OpenGene/fastp testdata](https://github.com/OpenGene/fastp/tree/dce5c40b861db8c649081e72a7b6449358a83775/testdata)의 `R1.fq`, `R2.fq`를 사용했다. 기존 `tests/official_data.json`의 고정 commit 및 SHA256 항목을 그대로 사용하고 `fetch_official_data`로 다운로드·검증했다. 원본 `data/`는 변경하지 않았다.

단일 및 페어 입력별로 CLI를 3회 실행했다. 스레드 2개, 기본 필터, `--overrepresentation_analysis`로 API 노드 실행과 동일한 분석 인자를 사용했다. CLI 인자는 노드 빌더를 사용하지 않고 독립적으로 구성했다. `commands.jsonl`과 CLI 인자를 출력 경로만 정규화해 대조했다.

- 단일 입력: JSON 숫자 항목 5,405개. 항목별 최대 반복 차이(허용 범위) 0, 노드 출력 차이 0.
- 페어 입력: JSON 숫자 항목 11,305개. 항목별 최대 반복 차이(허용 범위) 0, 노드 출력 차이 0.
- JSON의 모든 비숫자 leaf도 동일. FASTQ는 압축 해제한 전체 내용이 동일하고, HTML은 아래 메타데이터를 제외한 전체 내용이 동일.
- 제외: JSON `/command` 필드, HTML 첫 줄 title의 시각 부분, HTML footer의 실행 명령·버전·시각 줄. gzip 헤더는 비교하지 않고 압축 해제 내용으로 비교. 분석 데이터는 제외하지 않음.

`/prompt` 응답의 `node_errors == {}`, history의 `success`, 각 노드의 모든 기대 출력 파일 및 commands.jsonl을 함께 확인했다. 입력 경로 오류, 실행 파일 부재, 출력 파일 부재, 도구 오류, 출력 옵션 충돌, 병렬 반환 순서와 빈 mate 자리도 검사한다.

## 연결 및 제한

현재 `nodes/`에는 이 작업 이전 분석 노드 파일이 하나도 없었으며 `_MODULES`도 비어 있었다. 다른 도구를 임의로 구현하지 않고 **Fastp → Fastp → Fastp**를 API에서 실행했다. 2샘플 혼합 목록(z 페어, a 단일), 같은 폴더의 페어 파일, 별도 R1/R2 폴더의 세 경우 모두 끝까지 성공했다. 후속 노드 argv가 이전 노드의 출력 파일을 직접 받았고 sample id/샘플 수/mate 유무가 유지됐다. 병렬 반환 포트 순서 z,a와 빈 read2 자리도 직접 실행 테스트로 확인했다. 다른 도구의 앞뒤 노드와의 연결은 그 노드 파일이 없어 검증하지 못했다.

기존 `workflows/*.api.json`에는 Fastp를 사용하는 워크플로우가 없으므로 해당 도구의 기존 워크플로우 실행 항목은 적용되지 않는다.

기존 `pytest tests/test_comfyui_integration.py`는 **2 passed, 2 failed**다. 실패는 다른 분석 노드 23개 부재 및 기존 Salmon 워크플로우의 `SalmonIndex` 미등록 때문이며 원래 테스트를 약화하거나 수정하지 않았다. 따라서 Fastp 자체의 실행·동등성 검증은 통과했으나, 요청된 저장소 전체 통합 성공 기준은 충족하지 못했다.

## 재실행 및 증거

8190 포트의 임시 ComfyUI 서버에 이 저장소를 로드하고, 서버와 pytest 양쪽에 설치된 도구 bin 경로를 `COMFYBIO_TOOL_PATH`로 지정한다. 서버 출력은 작업 폴더 안으로 설정한다.

```bash
COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 python -m pytest tests/test_standalone_fastp.py -q --basetemp=_runs/fastp_validation/final_pytest
python -m pytest tests/test_comfyui_integration.py -q
```

API 환경 변수가 없으면 live API 검사 5개는 명시적으로 skip한다. 전체 20개 검사는 실행 파일과 네트워크를 필요로 한다. 검증 증거는 `_runs/fastp_validation/`의 `standalone.log`, `integration.log`, `tool_version.json`, `fastp_help.txt`, `comfyui.log`, `final_pytest/` 안에 있다. 각 비교에는 CLI argv/stderr, prompt/submission/history JSON, 항목별 허용 범위와 차이를 담은 `comparison.json`이 남는다. 검증용 ComfyUI 서버는 검증 후 종료했다.
