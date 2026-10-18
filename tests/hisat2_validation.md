HISAT2 구현 및 검증 결과

변경 파일: nodes/hisat2.py, nodes/registry.py, tests/official_data.json, tests/test_standalone_hisat2.py, tests/test_standalone_hisat2_rsem.py, tests/hisat2_validation.md. 기존 누락 실행 파일 테스트는 PATH 대신 find_tool을 패치하도록 고쳤다. find_tool은 PATH가 비어 있어도 Conda 실행 파일을 찾을 수 있다.

HISAT2Build와 HISAT2Align을 등록했다. 기존 workflows/*.json에는 HISAT2 참조가 없고, 테스트에는 두 클래스 이름만 존재하여 보존할 과거 입력 키나 출력 순서는 없었다. Build 출력은 hisat2_index 폴더이며, Align 입력은 hisat2_index, reads_fwd, rna_strandness와 선택적 reads_rev이다. Align 출력 순서는 sam, summary, unmapped_reads_fwd, unmapped_reads_rev이다. SAM은 헤더를 포함해 후속 정렬 도구가 읽을 수 있다. 모든 파일 포트는 STRING이고, 비활성 출력과 SE의 reverse 출력은 샘플별 빈 자리를 유지한다. PE의 unmapped 출력은 HISAT2 --un-conc 의미 그대로, concordant 정렬이 없는 쌍이다. 각 mate가 개별적으로 전혀 정렬되지 않았다는 뜻은 아니다.

버전 및 환경: 설치된 comfybio/bin/hisat2와 parallel_smoke/bin/hisat2 모두 2.2.3이다. 검증에서는 comfybio를 사용했다. Bioconda API의 latest_version도 2.2.3이다: https://api.anaconda.org/package/bioconda/hisat2 . 패키지 문서: https://bioconda.github.io/recipes/hisat2/README.html . rnaseq_aligners 도메인 YAML과 runtime 매핑에 hisat2 및 hisat2-build가 이미 등록되어 있으므로 변경하지 않았다. 이 서버에는 rnaseq_aligners 환경이 없어 검증 프로세스의 COMFYBIO_TOOL_PATH로 설치된 실행 파일을 지정했다. Conda 환경이나 YAML은 수정·설치하지 않았다.

명령 확인: hisat2 --help, hisat2-build --help, hisat2-inspect --help를 실행했다. _runs/hisat2/{align,build,inspect}_help.txt에 보관했다. 자주 사용하는 build/align을 노드로 제공하며 inspect는 이 구현 범위에 포함하지 않았다. threads=1, min_intronlen=20, max_intronlen=500000, dta=False, no_spliced_alignment=False가 설치 도구의 기본값이다. -k는 linear/graph 인덱스에 따라 기본값이 달라 위젯으로 고정하지 않았다. 가닥 방향은 select 상태에서 오류를 내고, unstranded 또는 SE F/R, PE FR/RF를 사용자가 고른다. 혼합 SE/PE 일괄 실행은 unstranded만 공통 적용할 수 있다. 나머지 분석 옵션은 extra_command를 shlex.split하여 그대로 전달한다. 관리하는 파일 경로, 입력 형식, 위젯 값과 헤더 억제/도움말/버전 같은 실행 우회 옵션은 충돌 오류를 낸다.

입력 범위: FASTQ와 FASTQ.gz의 파일·폴더·쉼표 목록, SE/PE와 빈 mate 자리, 폴더의 이름순 탐색을 지원한다. 기준 FASTA는 fa/fasta/fna 및 gzip 파일·폴더·목록을 받아 하나의 참조 인덱스로 만든다. 인덱스는 폴더·상위 폴더·prefix·구성 파일 경로로 받을 수 있고, .ht2/.ht2l 여덟 파일을 확인한다. 인덱스 하나를 전체 샘플에 공유하거나 샘플 수만큼 목록으로 받는다. 출력 존재 확인, 명령 기록, 실패 시 재시도하지 않는 동작을 구현했다. 기존 출력이 있는 디렉터리는 오류로 막아 이전 파일이 검증을 통과하는 일을 방지한다.

데이터 출처: 공식 DaehwanKimLab/hisat2 저장소의 커밋 0d244324f98de541bce04d45c75e83bc3522f7f4, example/reference/22_20-21M.fa와 example/reads/reads_{1,2}.fa. https://github.com/DaehwanKimLab/hisat2/tree/0d244324f98de541bce04d45c75e83bc3522f7f4/example . tests/official_data.json에 커밋 고정 raw URL 및 SHA256을 추가했고 fetch_official_data로 받았다. 공식 FASTA read 1,000쌍의 서열·이름·순서는 모두 유지하며 constant Phred+33 quality 40(I)을 붙여 FASTQ로 변환했다. 변환은 테스트 fixture에 명시했으며 원본 다운로드는 보존한다. data/ 파일은 변경하지 않았다.

검증 실행: COMFYBIO_TOOL_PATH에 설치된 comfybio/bin, bulk_rna_seq/bin, parallel_smoke/bin을 순서대로 지정하고, COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 및 PYTHONPATH=$PWD/engine/src에서 설치된 rna_seq_env Python으로 다음을 실행했다.

```sh
python -m pytest tests/test_standalone_hisat2.py \
  tests/test_standalone_hisat2_rsem.py::test_hisat2_reports_missing_binary \
  -q --basetemp=_runs/hisat2/validation_final
```

판정: 22 passed (11.29초). 원문 로그는 _runs/hisat2/tests_final.txt. 지정된 Python으로 ComfyUI 0.37.0을 CPU, 127.0.0.1:8190에서 실행했다. 8188/8189는 사용하지 않았다. 검증 종료 후 서버를 종료했다.

인덱스 생성과 네 가지 정렬 설정(SE unstranded, PE unstranded, SE R+dta, PE RF+dta)을 각각 동일한 입력과 2 threads로 독립 CLI 3회 실행하고 단일 노드 ComfyUI /prompt 실행과 비교했다. 정렬 사례의 extra_command는 --reorder --no-temp-splicesite --seed 7 --score-min L,0,-0.3이다. 각 반복 간 최대 항목 차이=0, 허용 범위=0, 노드와 기준 차이=0이다. 여덟 인덱스 파일의 bytes, SAM 헤더와 전체 정렬 필드, summary 전체 내용, 활성화된 SE/PE unmapped FASTQ bytes가 일치했다. 실행 경로를 정규화한 CLI argv와 commands.jsonl argv도 정확히 같았다. 테스트가 인자 목록을 독립 구성하며 노드의 명령 생성 함수를 사용하지 않는다. 실제 정렬 결과(예: PE unstranded의 1,000쌍, 100% concordant)를 확인했다. 각 사례의 comparison.json, prompt.json, submission.json, history.json과 CLI 로그는 _runs/hisat2/validation_final 아래에 있다.

비교에서 제외한 줄: SAM의 @PG 헤더(실행 명령의 출력 경로 포함)만 제외했다. 모든 다른 SAM 헤더와 정렬 행, summary, FASTQ, 인덱스 bytes는 그대로 비교한다. CLI stdout/stderr의 실행 진행 로그와 commands.jsonl은 분석 결과 비교 대상이 아니며, argv는 출력 디렉터리만 정규화하여 별도로 비교한다.

연결 검증: Cutadapt → HISAT2Align → Cutadapt를 /prompt로 실행했다. mixed SE/PE 목록(z,a 순서), paired 폴더(a,z 순서), forward/reverse 별도 폴더(a,z 순서)의 세 경우 모두 샘플 수=2, 순서와 id를 유지했다. 앞 노드의 read1/read2를 Align의 reads_fwd/reads_rev에 연결하고 Align의 unmapped_reads_fwd/rev를 뒤 Cutadapt의 read1/read2에 직접 연결했다. 추가 옵션 --nofw로 실제 비어 있지 않은 unmapped FASTQ를 만들고 뒤 노드가 처리하게 했다. 모든 노드가 기대 파일을 만들었으며 모든 /prompt 응답은 node_errors={}였다. 모든 포트의 순서와 SE reverse 빈 자리, 병렬 실행도 별도 실제 반환값으로 검증했다. Build의 폴더 출력을 Align이 직접 소비하며, 인덱스 상위 폴더와 구성 파일 입력도 확인했다. 기존 워크플로우에는 HISAT2가 없어 추가로 실행해야 하는 HISAT2 워크플로우는 없다.

미충족 사항: 요구된 tests/test_comfyui_integration.py를 수정 없이 실행한 결과 1 passed, 3 failed이다(_runs/hisat2/integration.txt). 등록 검사는 HISAT2 외 17개 미구현 노드(Bowtie2Align, BwaMem2Align, SalmonIndex 등)를 요구하고, 워크플로우 검사도 누락된 SalmonIndex에서 실패한다. 세 번째 실패는 사용한 pytest 환경에 pandas가 없기 때문이다. 따라서 HISAT2 단독·연결·일치성 검증은 통과했지만 저장소 전체 통합 테스트 통과 조건은 충족하지 못했다. 다른 도구 구현이나 환경 변경, 검사를 약화하는 수정은 하지 않았다.
