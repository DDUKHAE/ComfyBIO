# kallisto 검증 기록

## 구현 및 환경

- `nodes/kallisto.py`: KallistoQuant, KallistoIndex, KallistoH5Dump.
- `nodes/registry.py`: kallisto 등록.
- `tests/test_standalone_kallisto.py`: 계약, 오류, 공식 자료 기반 CLI/API 비교와 연결 검증.
- `tests/official_data.json`: 공식 테스트 파일 3개의 커밋 고정 URL 및 SHA256 등록.
- `tests/test_standalone_batch_samples.py`: 기존 kallisto 테스트에 명시적인 strandedness, run_info 산출물, 공통 실행 함수 mock 적용.
- 실행 파일: `/home/ydj/miniforge3/envs/parallel_smoke/bin/kallisto`, 버전 **0.52.0**.
- Bioconda 패키지: [kallisto](https://bioconda.github.io/recipes/kallisto/README.html), 확인한 최신 버전 0.52.0.
- 기존 `DEFAULT_TOOL_ENV_MAPPINGS['kallisto'] = 'rnaseq_aligners'` 유지. 이 서버의 설치본은 다른 환경 검색으로 발견됨. 검증 시 `CONDA_PREFIX=/home/ydj/miniforge3/envs/parallel_smoke` 사용.
- 설치, Conda 환경 및 `engine/envs/*.yaml` 수정 없음. `data/` 변경 없음.

`kallisto --help`, `quant --help`, `index --help`는 이 버전에서 미지원 옵션 오류와 함께 도움말을 출력한다. 모든 하위 명령은 인자 없이도 도움말을 출력하며 해당 방식으로 index, quant, quant-tcc, bus, h5dump, inspect, version, cite를 확인했다. 도움말은 `_runs/kallisto/help_*.txt`에 보관했다. 구현 범위는 bulk RNA-seq의 index/quant와 결과 변환 h5dump이다. single-cell bus와 TCC 분석은 별도 노드로 구현하지 않았다.

기존 KallistoQuant 입력 `kallisto_index`, `reads_fwd`, `reads_rev` 및 TSV/HDF5 출력 순서를 유지했다. 가닥 방향은 빈 선택 상태이며 명시적으로 지정해야 한다. 단일 말단 자료에는 fragment_length와 fragment_sd가 모두 양수여야 한다. 그 밖의 옵션은 extra_command로 전달하며, 경로·출력 형식·가닥 방향·위젯 설정을 덮어쓰는 옵션은 오류를 낸다. 인덱스 폴더는 `.idx`, `.kidx`, `.index` 파일을 검색한다.

## 공식 데이터와 기준

공식 [pachterlab/kallisto test](https://github.com/pachterlab/kallisto/tree/4e9f29cf3b021260415430c057a22469ca081391/test), 커밋 `4e9f29cf3b021260415430c057a22469ca081391`의 `transcripts.fasta.gz`, `reads_1.fastq.gz`, `reads_2.fastq.gz`. `fetch_official_data`로 받아 manifest SHA256 검증 후 사용했다. 완성된 기대 정량 출력은 없으므로 동일 입력·옵션·스레드 1로 CLI를 세 번 실행한 결과를 기준으로 삼았다.

## 실행과 결과

```bash
CONDA_PREFIX=/home/ydj/miniforge3/envs/parallel_smoke \
COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 \
python -m pytest tests/test_standalone_kallisto.py -q --basetemp=_runs/kallisto/pytest
```

**23 passed.** ComfyUI 0.37.0을 지정된 Python, CPU, 8190 포트로 실행했고 검증 후 종료했다. API 단독 실행으로 세 종류의 노드를 모두 검증했다. 모든 `/prompt` 응답의 `node_errors`가 `{}`이며 각 실행의 실제 산출물을 확인했다.

- paired unstranded, forward, reverse 및 single unstranded 정량화 비교 통과.
- bootstrap 0/2, seed 42, `--single-overhang` 전달 확인.
- 각 모드 CLI 3회와 API의 TSV 및 HDF5에서 h5dump로 추출한 정량값·부트스트랩 값 비교: **모든 항목 허용 범위 0, 최대 차이 0**.
- 명령은 API의 `commands.jsonl`과 CLI의 `native_commands.jsonl`에서 비교했다. 독립 실행의 인덱스/출력/임시 경로만 정규화했다.
- 인덱스 파일의 바이너리 SHA256은 CLI 반복 간에도 달랐다. 바이너리 일치 판정 대신 `inspect` 전체 출력(14 targets, 22,118 k-mers, 21 unitigs 등)을 비교했으며 차이 0이다. 각 CLI 인덱스로 수행한 정량 결과와 API 인덱스로 수행한 결과도 모두 일치했다. 전체 바이너리의 결정성은 보장하지 않는다.
- 비교에서 제외한 줄: 원본 및 h5dump `run_info.json`의 `start_time`, `call` 줄. HDF5는 바이너리 대신 h5dump의 모든 TSV(bootstrap 포함) 및 나머지 run_info 줄을 비교했다. 이 버전 h5dump의 run_info에는 따옴표 없는 `dummy k-mer length`가 있어 JSON 파싱 대신 줄 비교를 사용했다. 이 상수 줄은 제외하지 않았다.

연결: **Fastp → KallistoQuant → KallistoH5Dump**, KallistoIndex가 인덱스를 공급. 두 샘플을 `z,a` 순서로 입력하고 max_parallel=2로 실행했다. PreviewAny로 받은 모든 포트의 경로에서 샘플 수 2, 순서 `z,a`, 샘플 id 보존을 확인했다. 모든 파일이 존재하며 H5Dump TSV와 Quant TSV가 바이트 단위로 같았다. 값을 수동으로 고치지 않았다. 기존 `workflows/*.api.json`에는 Kallisto 노드가 없다.

세부 명령, API 요청/응답/history, 항목별 허용 범위와 차이는 `_runs/kallisto/pytest/`에 있다. 요약 로그는 `_runs/kallisto/pytest.log`.

## 전체 저장소 테스트의 제한

`pytest tests/test_comfyui_integration.py -q`: **2 passed, 2 failed**. 실패 원인은 이 작업과 별개로 없는 BedGraphToBigWig, BedtoolsGenomeCoverage, DESeq2, Preseq, RSEMCalculateExpression, RSEMPrepareReference, RSeQCInferExperiment, StringTie, Tximport 노드이다. 기존 workflow의 Tximport 미등록 검사도 실패한다. 전체 통합 테스트 통과 조건은 달성하지 못했으며, 테스트 조건을 완화하거나 다른 도구를 임시 등록하지 않았다. 로그: `_runs/kallisto/integration.log`.

기존 batch 테스트 모듈 전체는 최상위 `nodes.tximport` import 때문에 수집되지 않는다. 로그: `_runs/kallisto/contracts.log`. kallisto의 실제 다중 샘플 동작은 위 API 테스트에서 별도로 검증했다.
