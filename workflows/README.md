# Workflows

Results 실험(`docs/results-experiment-plan.md`)에서 쓰는 워크플로만 둡니다. 각 워크플로는 UI 형식(`*.json`)과 서버 제출용 API 형식(`*.api.json`)으로 생성됩니다. JSON은 레지스트리의
실제 노드 시그니처를 읽어 생성하므로, 노드를 바꿨으면 JSON을 손으로 고치지 말고 다시 생성하세요.
생성 시 필수 입력 누락, 위젯 수 불일치, 끊어진 링크, 포트 자료형 불일치를 검사합니다.

```bash
python engine/scripts/generate_case_study_workflows.py
```

| 파일 | 용도 | 상태 |
|---|---|---|
| `paper_gse110004_methods.json` | Wu et al. 2018 (GSE110004) 공개 Methods를 축소 입력(4 run × 50,000 pair, chrI)으로 재실행. E1 분석 안정성·E2 워크플로우 재현성에 사용 | E1·E2 실행 완료 (아래 버전 주의) |
| `e3_airway_parallel.json` | GSE52778 8샘플 Salmon 정량을 `max_parallel` = 1, 2, 4, 8로 실행하는 E3 병렬 처리 평가 | 생성·구조 검증 완료. 데이터는 `data/download_case_study_data.py e3` |

E1·E2에서 실행한 파일은 커밋 `7212227`의 버전입니다(SHA-256은 `results/paper_validation/reproducibility/workflow_sha256.txt`).
이후 여러 배치 노드에 `max_parallel`이 추가되어 현재 파일은 해당 노드의 위젯 값 끝에 `1`(순차 실행)이 붙은 것만 다릅니다.
새 위젯을 맨 뒤에 두었으므로 E2 당시의 JSON과 PNG도 기존 값이 그대로 들어가고 `max_parallel`만 기본값 1이 됩니다.

`paper_gse110004_methods.png`는 ComfyUI 화면에서 내보낸 워크플로 내장 PNG입니다. ComfyUI 캔버스에 끌어다 놓으면 그래프가 복원됩니다(원본 JSON과의 비교: `results/paper_validation/reproducibility/png_restore.json`).

## paper_gse110004_methods

원 논문 Methods(GEO GSM2879618)의 각 단계를 노드로 옮겼습니다. 노드 기본값은 범용으로 두고,
**원 논문 파라미터는 모두 이 워크플로의 위젯 값으로 지정**했습니다.

| 원 논문 단계 | 노드 | 워크플로에서 지정한 값 |
|---|---|---|
| cutadapt 1.9.1 | `Cutadapt` | `-a/-A AGATCGGAAGAGC`, `quality_cutoff=20`, `minimum_length=25` |
| rsem-prepare-reference | `STARGenomeGenerate`, `RSEMPrepareReference` | chrI FASTA + GTF, `sjdb_overhang=100` |
| RSEM `--star` 정렬 | `STARAlignReads` | RSEM 1.3.0이 STAR에 넘기는 ENCODE3 파라미터 전체, `twopass_mode=None`, `quant_mode=TranscriptomeSAM` |
| RSEM `--forward-prob 0` | `RSEMCalculateExpression` | `strandedness=reverse` |
| 유전자 count 행렬 | `Tximport` | RSEM `expected_count`, `counts_from_abundance=no` |
| DESeq2, padj ≤ 0.01 | `DESeq2` | `WT` 기준 `RAP1_IAA_30M`, `alpha=0.01` |
| BamTools filter | `SamtoolsView` | `-q 255 -f 3 -F 268` |
| genomeCoverageBed | `BedtoolsGenomeCoverage` | `-du`, 가닥 분리, `+`(antisense) 음수화, DESeq2 `coverage_scale_factors`(1/sizeFactor를 `<샘플>\t<값>` 줄로 쓴 파일의 경로)를 샘플 이름으로 연결 |
| wigToBigWig | `BedGraphToBigWig` ×2 | 염색체 크기는 STAR 인덱스의 `chrNameLength.txt` |

원 논문과의 차이는 JSON의 `extra.benchmark.deviations`에 기록했습니다.

## 실행 전 확인

1. **Conda 환경**: `engine/envs/bulk_rna_seq.yaml` (배포용 최신 버전). 수치 비교 실험은 원 논문 버전 환경에서 실행합니다.
2. **경로**: 위젯 경로는 리포지터리 루트 기준 상대경로입니다.
3. **입력**: `data/download_case_study_data.py cs1`로 받은 nf-core/test-datasets `e07c1b1` 파일. sha256은 `data/manifest.lock.json`에 있습니다.
