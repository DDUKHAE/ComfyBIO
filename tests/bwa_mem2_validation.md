# BWA-MEM2 검증

구현 파일은 `nodes/bwa_mem2.py`이며 `BwaMem2Index`, `BwaMem2Align` 두 노드를 제공한다. `nodes/registry.py`에 등록했고, `engine/src/bioflow/runtime/command_runner.py`의 `bwa-mem2` 매핑을 실제 설치된 `variant_analysis` 환경으로 수정했다. Conda 환경, `engine/envs/*.yaml`, `data/`는 변경하지 않았다.

설치된 바이너리 `<CONDA>/envs/variant_analysis/bin/bwa-mem2`의 버전은 2.2.1이다. Bioconda의 패키지 이름은 `bwa-mem2`, 최신 등록 버전은 2.3이다([recipe](https://bioconda.github.io/recipes/bwa-mem2/README.html), [package API](https://api.anaconda.org/package/bioconda/bwa-mem2)). 설치하지 않고 기존 버전으로 검증했다. 실행 파일의 `--help`는 지원하지 않아 unknown command를 반환한다. 전체 명령 목록과 `index`, `mem` 도움말을 각각 실행해 `_runs/bwa_mem2/*help.txt`, `commands.txt`, `version.txt`에 저장했다. 실제 SIMD 실행 파일은 같은 환경의 `bwa-mem2.avx512bw`이다.

테스트는 `tests/test_standalone_bwa_mem2.py`에 있다. 공식 저장소의 [test 폴더](https://github.com/bwa-mem2/bwa-mem2/tree/97978f950c3aa240a168bb688908b6a3e1e7644e/test)는 C++ 단위 테스트 소스만 제공한다. 따라서 `tests/official_data.json`에 이미 등록된 nf-core/test-datasets의 Sarek 자료를 `fetch_official_data`로 받았다. 커밋은 `24cdbea48c4415a29f668a724ce602fef8fed813`, manifest 키는 `sarek_ref.fasta`, `sarek_R1.fastq.gz`, `sarek_R2.fastq.gz`이다. 기존 고정 URL 및 SHA256을 재사용하므로 manifest는 수정하지 않았다. 원본 입력을 변환하지 않았다.

검증 서버는 ComfyUI 0.37.0, CPU, 127.0.0.1:8190이다. 실행 Python은 사용자 지정 가상환경을 사용했다. pytest는 기존 `python`으로 실행했다. 실행 시 `CONDA_PREFIX=<CONDA>`를 지정하여 공통 실행기가 기존 환경을 찾도록 했다.

```sh
CONDA_PREFIX=<CONDA> COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 python -m pytest tests/test_standalone_bwa_mem2.py -q --basetemp=_runs/bwa_mem2/verified
CONDA_PREFIX=<CONDA> python -m pytest tests/test_rnaseq_nodes_comfyui_contract.py -q -k bwa_mem2
CONDA_PREFIX=<CONDA> python -m pytest tests/test_comfyui_integration.py -q
```

인덱스 생성은 CLI에서 3회 실행한 다섯 파일(`.0123`, `.amb`, `.ann`, `.bwt.2bit.64`, `.pac`)의 모든 바이트와 단일 노드 API 출력을 비교한다. 제외 바이트는 없다. SAM 정렬은 기본 SE, 기본 PE, 사용자 설정 PE 세 조건을 각각 동일 인자로 CLI에서 3회 반복하고 단일 노드 API 출력과 비교한다. 모든 정렬은 2 threads를 사용한다. 사용자 설정은 `-k 17 -w 80 -T 20 -Y -M -K 1000000`이다. 기본 PE에서 116개 정렬 레코드 중 2개, 사용자 설정 PE에서 116개 중 8개가 mapped이다. 기본 SE는 58개이며 mapped는 없다.

반복 최대 차이와 허용 범위는 0이며 노드 차이도 0이다. SAM에서는 실행 명령 메타데이터 `@PG` 줄만 제외하고 나머지 헤더 및 모든 정렬 필드를 정확히 비교한다. stderr의 벤치마크 시간은 SAM 분석 결과가 아니므로 비교 대상이 아니다. `commands.jsonl`과 독립적으로 구성한 CLI argv도 비교하며, 인덱스 생성에서는 출력 폴더 경로만 정규화한다. 각 조건의 `comparison.json`에 결과를 기록한다.

입출력 포트는 모두 STRING 경로이다. 인덱스는 폴더로 반환하고 정렬 결과는 `<sample_id>.aligned.sam`으로 반환한다. 기존 테스트의 `BwaMem2Align(indexed_reference, read1, output_dir, read2=...)` 호출과 단일 SAM 출력 계약을 유지한다. FASTQ 파일/폴더/목록, reference 파일/폴더/목록, index 폴더/접두사/구성 파일/목록을 지원한다. 여러 인덱스는 샘플과 위치로 대응하며 단일 인덱스는 공유한다. 기본값은 native -k 19, -w 100, -T 30, -t 1이다. 기본값 옵션을 생략하여 extra_command의 -A에 따른 native 점수 기본값 조정도 유지한다. BWA-MEM2는 라이브러리 가닥 방향을 받는 옵션이 없고 PE 방향과 삽입 길이를 추정하므로, 다른 도구의 strand 위젯은 추가하지 않았다. 기타 옵션은 shlex로 분리하여 셸 없이 전달하며 출력 경로와 입력 pairing을 바꾸는 -o/-p는 오류로 알린다.

연결은 `Cutadapt → BwaMem2Align`을 API에서 직접 연결해 mixed_list(z,a; PE/SE 혼합), paired_directory(a,z), separate_directories(a,z) 세 조건으로 검증했다. 중간 파일과 mate 자리, 정렬 명령이 원래 출력 경로를 그대로 받는지, 결과 SAM 파일과 샘플 id/수/순서를 확인한다. 동시 실행의 반환 순서는 별도 실제 호출로도 확인하고 API 결과와 SAM 내용을 비교한다. API 요청은 총 7개이며 각 응답의 node_errors가 {}, history가 success이고 모든 노드의 예상 출력 파일을 검사한다. 프롬프트·응답·history는 각 evidence 폴더에 있다.

미충족 사항: 현재 저장소에는 SAM을 받는 후속 노드가 없다(`nodes/samtools.py`도 없음). 따라서 요구한 앞뒤 3노드 연결은 검증할 수 없으며, 입력 연결만 통과했다. 기존 workflows/*.json에는 BWA-MEM2를 쓰는 워크플로우가 없다. 전체 통합 테스트는 2 passed, 2 failed이며 BWA-MEM2와 무관한 미구현 노드 15개 및 기존 워크플로우의 SalmonIndex 누락이 원인이다(`_runs/bwa_mem2/integration.txt`). 다른 도구 구현이나 테스트 완화는 하지 않았다. BWA-MEM2의 실행·일치성·입력 연결은 통과했지만 전체 성공 기준은 아직 미충족이다.

최종 결과: standalone 24 passed, BWA-MEM2 공통 노드 규격 3 passed, 저장소 통합 검사 2 passed / 2 failed. 최종 코드로 서버를 다시 시작해 API 검증을 실행했고, 실행 증거는 `_runs/bwa_mem2/verified/`와 `verified.txt`에 남겼다. 검증 종료 후 이번 작업에서 띄운 8190 서버를 종료했다.
