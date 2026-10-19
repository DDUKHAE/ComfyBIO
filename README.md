# ComfyBIO

ComfyUI 기반 고신뢰도 생물정보학 워크플로우 관리 확장 시스템 (Bioinformatics Workflow Management System Extension for ComfyUI).

ComfyBIO는 검증된 오픈소스 비순환 방향 그래프(DAG) 인터페이스인 ComfyUI를 생물정보학 파이프라인 제어 엔진으로 확장하여, 대용량 멀티오믹스 데이터의 전처리, 정렬, 정량, 유전체 변이 분석, 차등 발현(DEG), 메타게놈 분류 및 출판급 시각화를 시각적 캔버스 상에서 직관적으로 구성하고 재현 가능하게 실행합니다.

---

## 1. 핵심 아키텍처 및 특징

- **엄격한 과학적 무결성**: 임의의 합성 데이터(synthetic fallback) 및 난수 기반 플레이스홀더를 전면 배제하며, 모든 분석 및 시각화는 실제 생물학 데이터와 공식 도구 바이너리에 기반합니다.
- **논문 실험에 쓴 24개 노드**: tximport(Python) 1개와 외부 명령행 도구 노드 23개(fastp, Trim Galore, Trimmomatic, cutadapt, STAR, HISAT2, Bowtie2, BWA-MEM2, Salmon, kallisto, RSEM, StringTie, SAMtools, BEDTools, bedGraphToBigWig, RSeQC, preseq, DESeq2). 다른 도구의 노드는 [노드 생성 프롬프트](supplementary_file_s2_node_generation_prompt.md)로 만들어 추가합니다.
- **입력 반응형 캐시 무효화 (`IS_CHANGED`)**: 파일 경로, 파일 크기(`st_size`), 최종 수정 시각(`st_mtime_ns`) 및 파라미터 해싱 기반의 결정론적 캐시 키를 생성하여, 파라미터 또는 파일 변경 시 영향받는 서브그래프만 선택적으로 재실행합니다 (캐시 판정 지연 **0.15 ms** 이내).
- **자동 감사 추적 (Audit Trail)**: 모든 외부 도구 실행 시 작업 디렉터리에 `run_manifest.json`, `run_manifest.sh`, `stdout.log`, `stderr.log`를 자동 기록하여 완전한 독립 재실행성을 보장합니다.
- **초경량 런타임 오버헤드**: 네이티브 바이너리 직접 실행 대비 래퍼 오버헤드는 단 **0.0023초 (1.0%)** 수준이며, 파일 경로(`STRING`) 포트 전달 아키텍처로 백엔드 파이썬 프로세스 메모리를 안전하게 보존합니다 (Peak RSS: **136 MB**).

---

## 2. 노드 분류 및 워크플로우 검증 현황

Results 실험에 쓰는 워크플로우는 `workflows/` 디렉터리에 JSON으로 제공됩니다(`paper_gse110004_methods.json`: GSE110004 원 논문 Methods의 축소 입력 재실행). ComfyUI 웹 인터페이스에서 JSON을 불러오면 전체 그래프와 파라미터가 복원됩니다. 목록과 파라미터는 [`workflows/README.md`](workflows/README.md)를 참고하세요.

등록 노드 24개의 분류, 실행 환경, 검증 등급 및 입출력 명세는 다음 자료에 공개되어 있습니다:
- [보충표 S1: 전체 노드 카탈로그 (Supplementary Table S1)](supplementary_table_s1_node_catalog.md)
- [기준선 도구 및 nf-core 동등성 비교 보고서](results/validation/baseline_concordance_report.md)
- 노드 검증 매트릭스, 사례 연구 실험 프로토콜(입력 SHA-256 명세 포함), 독립 재현성 가이드는 원고와 함께 제출되는 보충 파일로 제공됩니다.

---

## 3. 설치 및 환경 구성

### 3.1 기본 요구조건
- Linux x86_64 (검증 환경: Ubuntu 20.04)
- ComfyUI (검증 버전 0.37.0)
- Conda 또는 Mamba (Miniforge 권장)

### 3.2 설치
```bash
cd ComfyUI/custom_nodes
git clone https://github.com/DDUKHAE/ComfyBIO.git
cd ComfyBIO
python install.py        # engine/envs/*.yaml로 Conda 환경 생성 (ComfyUI-Manager로 설치하면 자동 실행)
```
이후 ComfyUI를 다시 시작하면 `ComfyBIO/...` 분류에 노드가 나타납니다. 특정 환경만 만들려면 `COMFYBIO_ENVS=bulk_rna_seq,preseq python install.py`처럼 지정합니다.

### 3.3 Conda 환경
노드는 도구를 `COMFYBIO_TOOL_PATH` → 도구별 도메인 환경 → 나머지 Conda 환경 → 시스템 `PATH` 순서로 찾으므로, 사용자가 만든 환경에 도구를 추가하거나 버전을 바꿔도 그대로 쓸 수 있습니다.
- `bulk_rna_seq`: fastp, trimmomatic, cutadapt, STAR, RSEM, Salmon 2.8.0, SAMtools, BEDTools, bedGraphToBigWig, RSeQC, DESeq2, tximport
- `rnaseq_aligners`: HISAT2, Bowtie2, BWA-MEM2, kallisto, StringTie, Trim Galore
- `preseq`: preseq (SAMtools 1.24와 zlib 충돌로 분리)
- `gse110004_paper`: E1/E2의 원 논문 도구 버전 (이름을 지정할 때만 생성)

### 3.4 논문 환경 재현 (선택)
`engine/envs/locks/`에는 논문 실험에 쓴 환경의 linux-64 잠금 파일이 있습니다. 같은 패키지 빌드로 환경을 다시 만들 때만 사용합니다:
```bash
conda create -n bulk_rna_seq --file engine/envs/locks/bulk_rna_seq_linux-64.txt
```
각 파일의 용도는 [`engine/envs/locks/README.md`](engine/envs/locks/README.md)를 참고하세요.

---

## 4. 자동화 테스트 스위트 검증

저널 투고 기준의 엄격한 재현성을 입증하기 위해 계층화된 pytest 검증 스위트를 제공합니다:

```bash
# 1. 실행 계약, 환경 격리, 캐시 무효화 및 산출물 무결성 회귀 검증
pytest -v tests/test_execution_contract.py

# 2. ComfyUI 그래프 위상 정렬 및 DAG 라이프사이클 검증
pytest -v tests/test_comfyui_graph_execution.py

# 3. 원 도구(Native CLI / Bioconductor)와의 수치 동등성 E2E 검증
pytest -v -m e2e tests/test_native_concordance.py

# 4. 비교기 결함 주입 차단 검증 (10종 결함 전수 통과)
pytest -v tests/test_comparator_fault_injection.py

# 5. ComfyUI 노드 등록, 포트 서명 및 그래프 무결성 통합 검증
pytest -v tests/test_comfyui_integration.py

# 6. 기본 자동화 테스트 스위트(10개 모듈 63개 테스트) 전수 실행
pytest -v
```

---

## 5. 런타임 오버헤드 벤치마크 실행

네이티브 CLI와 ComfyBIO 노드 및 캐시 적중 속도를 직접 측정하려면 다음 스크립트를 실행합니다:

```bash
python3 engine/scripts/measure_overhead.py
```

결과는 `results/overhead_benchmark/overhead_summary.json` 및 마크다운 리포트로 저장됩니다.

---

## 6. 라이선스

본 소프트웨어는 [MIT License](LICENSE)에 따라 자유롭게 사용 및 수정할 수 있습니다.
