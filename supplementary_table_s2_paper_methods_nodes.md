# 보충표 S2. GSE110004 원 논문 절차와 ComfyBIO 노드 대응

| 원 논문 단계 | 원 논문 명령과 파라미터 | ComfyBIO 노드 | 워크플로우에 지정한 값 |
| :--- | :--- | :--- | :--- |
| 어댑터·품질 트리밍 | cutadapt 1.9.1 `--minimum-length=25 --quality-cutoff=20 -a/-A AGATCGGAAGAGC` | `Cutadapt` | 원 논문 값과 동일 |
| 참조 준비 | `rsem-prepare-reference` (STAR 인덱스 포함) | `STARGenomeGenerate`, `RSEMPrepareReference` | 같은 FASTA·GTF, `sjdbOverhang 100` |
| 정렬 | RSEM 1.3.0이 호출하는 STAR 2.5.2a | `STARAlignReads` | RSEM `--star`가 STAR에 넘기는 파라미터 전체, 2-pass 미사용, `TranscriptomeSAM` |
| 정량 | RSEM 1.3.0 `--forward-prob 0` | `RSEMCalculateExpression` | `strandedness=reverse` |
| 유전자 count 행렬 | RSEM 유전자 수준 결과 | `Tximport` (Soneson et al., 2015) | RSEM `expected_count`, `countsFromAbundance=no` |
| 차등발현 | DESeq2 1.12.3, padj ≤ 0.01 | `DESeq2` | 기준 `WT`, 비교 `RAP1_IAA_30M`, `alpha=0.01` |
| BAM 필터 | BamTools filter (MAPQ 255, 짝 정렬, 1차 정렬) | `SamtoolsView` | `-q 255 -f 3 -F 268` |
| 가닥별 coverage | genomeCoverageBed `-bg -split -du -strand -scale` | `BedtoolsGenomeCoverage` | 가닥 분리, antisense(`+`) 음수화, DESeq2 size factor의 역수를 샘플 이름으로 연결 |
| bigWig 변환 | wigToBigWig `-clip` | `BedGraphToBigWig` | 염색체 크기는 STAR 인덱스의 `chrNameLength.txt` |

원 논문과의 차이는 다음과 같다. 원 논문에서는 RSEM이 STAR를 직접 호출하였으나, 본 그래프에서는 RSEM 1.3.0 소스에 정의된 STAR 파라미터를 STAR 노드에 그대로 지정한 뒤 그 transcriptome BAM을 RSEM 노드에 전달하였다. STAR genome BAM은 좌표순으로 정렬하였다. 축소 참조(230 kb)에 맞춰 `genomeSAindexNbases`를 8로 설정하였다. 원 논문의 "DESeq2 정규화 계수"는 size factor의 역수로 해석하였다. bigWig 변환에는 wigToBigWig 대신 bedGraphToBigWig를 사용하였다. 원 논문의 DESeq2 1.12.3은 bioconda에 없어 가장 가까운 1.12.4를 사용하였다. 이 여섯 가지 차이는 워크플로우 파일의 `extra.benchmark.deviations`에 기록하였다.
