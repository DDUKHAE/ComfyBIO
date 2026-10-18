# Bowtie2 검증 결과

- 구현: `nodes/bowtie2.py`의 `Bowtie2Align`, `Bowtie2Build`.
- 등록: `nodes/registry.py`.
- 실행 환경 매핑: `engine/src/bioflow/runtime/command_runner.py`의 `bowtie2`, `bowtie2-build`, `bowtie2-inspect`를 설치된 `epigenomics`로 지정.
- 검증 코드/자료: `tests/test_standalone_bowtie2.py`, `tests/official_data.json`.
- 환경 설치 및 YAML 변경 없음. `data/` 수정 없음.

설치된 실행 파일 `/home/ydj/miniforge3/envs/epigenomics/bin/bowtie2`는 2.5.5이다. Bioconda 패키지 API의 latest_version도 2.5.5로 확인했다(https://api.anaconda.org/package/bioconda/bowtie2). align/build/inspect 도움말은 `_runs/bowtie2/*_help.txt`에 기록했다. 자주 쓰는 정렬 모드, preset, fragment 길이, threads를 위젯으로 제공하고 나머지 분석 옵션은 extra_command로 전달한다. 쌍별 읽기의 방향은 fr/rf/ff 중 명시해야 한다. 경로·입력 형식·헤더 제거 등 경로 포트 계약을 깨는 옵션은 오류로 알린다.

자료는 공식 BenLangmead/bowtie2의 v2.5.5 커밋 `0c6a1c75e047ad8bf70c178fa3cb1528fba6adc2`의 `example/reference/lambda_virus.fa`, `example/reads/reads_1.fq`, `reads_2.fq`이다. 원본을 변환하지 않았으며, 고정 URL과 SHA256을 manifest에 등록하고 fetch_official_data로 받았다.

ComfyUI 0.37.0을 CPU, 127.0.0.1:8190에서 실행했다. 별도 설치 없이 기존 Python에 있는 pytest를 사용했다.

```sh
CONDA_PREFIX=/home/ydj/miniforge3/envs/epigenomics COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 python -m pytest tests/test_standalone_bowtie2.py -q --basetemp=_runs/bowtie2/pytest
CONDA_PREFIX=/home/ydj/miniforge3/envs/epigenomics python -m pytest tests/test_standalone_bowtie2.py -q -k 'complete_index_resolution or discovery' --basetemp=_runs/bowtie2/extra_checks
CONDA_PREFIX=/home/ydj/miniforge3/envs/epigenomics python -m pytest tests/test_comfyui_integration.py -q
```

첫 실행 25 passed, 추가한 index/discovery 검증 3 passed, 총 28개 통과. 인덱스 생성 및 SE/PE × end-to-end/local 네 조건을 동일 인자와 2 threads로 CLI에서 각각 3회 실행하고 단일 노드 API 출력과 비교했다. 실제 argv를 저장하고 commands.jsonl과 출력 폴더 경로만 정규화하여 동일함을 확인했다. 반복 최대 차이와 허용 범위는 0, 노드 차이도 0이다. 인덱스 여섯 파일은 모든 바이트를 비교했다. SAM에서 실행 경로가 들어가는 `@PG` 줄만 제외했다. 정렬 레코드, 나머지 헤더, summary 전체, 생성한 미정렬 FASTQ는 모두 정확히 일치했다. 비교 결과는 각 실행 폴더의 comparison.json에 있다. 정렬 비교에는 `--reorder --seed 7`을 양쪽에 동일하게 사용했다.

연결은 저장소의 `Cutadapt → Bowtie2Align → Cutadapt`로 검증했다. mixed_list(순서 z,a, PE/SE 혼합), paired_directory(이름순 a,z), separate_directories(a,z)의 세 형태 모두 포트를 직접 연결하여 완주했다. 정렬 노드는 `--no-mixed --no-discordant --score-min L,0,0`으로 미정렬 FASTQ를 생성했다. 각 단계의 출력 파일과 샘플 id, 수, 순서, SE의 빈 read2 자리를 확인했고 마지막 Cutadapt의 기록 명령에서 앞 단계의 출력 경로를 그대로 사용함을 확인했다. 모든 반환 포트의 순서도 직접 검사했다. Bowtie2를 참조하는 기존 workflows/*.json은 없다.

총 8개 API 요청(인덱스 1, 정렬 4, 연결 3)의 node_errors는 모두 {}, history는 모두 success이며 각 노드의 기대 출력 파일을 확인했다. 증거는 `_runs/bowtie2/pytest/`의 prompt.json, submission.json, history.json, commands.jsonl 및 출력 파일에 있다. 검증 후 띄운 ComfyUI 서버를 종료했다.

미충족 조건: 저장소 전체 통합 테스트는 2 passed, 2 failed이다. 등록 검사에는 Bowtie2와 무관한 미구현 노드 16개가 남아 있고, 기존 e3_airway_parallel.api.json에는 미등록 SalmonIndex가 있다. 전체 로그는 `_runs/bowtie2/integration.txt`에 있다. 따라서 Bowtie2 자체의 구현·일치성·연결 검증은 통과했으나 전체 통합 테스트 통과 조건은 미충족이다. 다른 도구를 추가하거나 테스트를 약화하지 않았다.
