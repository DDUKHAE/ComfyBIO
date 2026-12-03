"""Generate publication supplementary tables (S1, S2, S3) in Markdown and Excel.

Outputs written to the repository root:
- supplementary_table_s1_workflow_catalog_en.md
- supplementary_table_s1_workflow_catalog.md
- supplementary_table_s2_node_catalog_en.md
- supplementary_table_s2_node_catalog.md
- Supplementary_Tables.xlsx (sheets: Table_S1_Workflows, Table_S2_Nodes, Table_S3_WMS_Comparison, Workflow_References)
"""

from __future__ import annotations

import ast
from collections import Counter
import inspect
import json
from pathlib import Path
import re
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
ENGINE_SRC = ROOT / "engine" / "src"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ENGINE_SRC) not in sys.path:
    sys.path.insert(0, str(ENGINE_SRC))

from bioflow.runtime import command_runner as cr  # noqa: E402
from nodes.registry import (  # noqa: E402
    NODE_CLASS_MAPPINGS,
    NODE_DISPLAY_NAME_MAPPINGS,
    NODE_STAGE_MAPPINGS,
)

DOMAIN_ORDER: list[tuple[str, str, str, tuple[int, int]]] = [
    ("Metagenomics", "Metagenomics & Viral", "Metagenomics & Viral (메타게놈·바이러스)", (9, 7)),
    ("Transcriptomics", "Transcriptomics", "Transcriptomics (전사체)", (12, 0)),
    ("Epigenomics", "Epigenomics & 3D Genome", "Epigenomics & 3D Genome (후성유전체·3D 유전체)", (8, 2)),
    ("Variant Calling", "Variant Calling & Ancient DNA", "Variant Calling & Ancient DNA (변이 검출·고대 DNA)", (4, 2)),
    ("Genome Assembly", "Genome Assembly & QC", "Genome Assembly & QC (유전체 어셈블리·QC)", (3, 2)),
    ("Comparative Genomics", "Comparative Genomics", "Comparative Genomics (비교유전체·범유전체)", (3, 0)),
    ("Long-Read & Genomics", "Long-Read Genomics & Isoforms", "Long-Read Genomics & Isoforms (장리드 전사체·구조변이)", (2, 1)),
    ("Read Preprocessing", "Read Preprocessing & Simulation", "Read Preprocessing & Simulation (리드 전처리·시뮬레이션)", (3, 0)),
    ("Single-Cell", "Single-Cell Omics", "Single-Cell Omics (단일세포 전사체)", (2, 0)),
    ("Quality Control", "Quality Control", "Quality Control (시퀀싱 품질 점검)", (1, 0)),
    ("Structural Biology", "Structural Biology", "Structural Biology (단백질 구조 예측)", (1, 0)),
]

MODULE_ORDER: list[tuple[str, str, str]] = [
    ("inputs", "Inputs & Workspace", "Inputs & Workspace (입력·워크스페이스)"),
    ("preprocessing", "Read Preprocessing", "Read Preprocessing (리드 전처리)"),
    ("qc", "Quality Control", "Quality Control (품질 관리)"),
    ("alignment", "Sequence Alignment", "Sequence Alignment (서열 정렬)"),
    ("bam_processing", "Alignment Processing", "Alignment Processing (정렬 후처리)"),
    ("quantification", "Quantification", "Quantification (정량 분석)"),
    ("differential_expression", "Differential Expression", "Differential Expression (차등 발현)"),
    ("variant_calling", "Variant Calling", "Variant Calling (변이 검출)"),
    ("epigenomics", "Epigenomics", "Epigenomics (후성유전체)"),
    ("assembly", "Genome Assembly", "Genome Assembly (유전체 조립)"),
    ("metagenomics", "Metagenomics", "Metagenomics (메타게놈)"),
    ("single_cell", "Single-Cell", "Single-Cell (단일세포)"),
    ("structural_biology", "Structural & Comparative", "Structural & Comparative (구조·비교유전체)"),
    ("visualization", "Visualization (Standby)", "Visualization (시각화 예비)"),
]

_RSCRIPT_IMPLICIT_PKGS = {
    "DESeq2": "bioconductor-deseq2",
    "Tximport": "bioconductor-tximport",
}

FRAMEWORK_REFERENCES: list[dict[str, str]] = [
    {
        "pipeline": "nf-core (framework, 2020)",
        "type": "Framework",
        "full_ref": "Ewels PA, Peltzer A, Fillinger S et al. The nf-core framework for community-curated bioinformatics pipelines. Nat Biotechnol 2020;38:276–8. doi:10.1038/s41587-020-0439-x",
        "full_ref_md": "Ewels PA, Peltzer A, Fillinger S *et al*. The nf-core framework for community-curated bioinformatics pipelines. *Nat Biotechnol* 2020;**38**:276–8. doi:10.1038/s41587-020-0439-x",
        "primary_doi": "10.1038/s41587-020-0439-x",
        "zenodo_doi": "—",
        "url": "https://nf-co.re",
    },
    {
        "pipeline": "nf-core (framework, 2025)",
        "type": "Framework",
        "full_ref": "Langer BE, Amaral A, Baudement M-O et al. Empowering bioinformatics communities with Nextflow and nf-core. Genome Biol 2025;26:228. doi:10.1186/s13059-025-03673-9",
        "full_ref_md": "Langer BE, Amaral A, Baudement M-O *et al*. Empowering bioinformatics communities with Nextflow and nf-core. *Genome Biol* 2025;**26**:228. doi:10.1186/s13059-025-03673-9",
        "primary_doi": "10.1186/s13059-025-03673-9",
        "zenodo_doi": "—",
        "url": "https://nf-co.re",
    },
]

_FW_REF_EN = "nf-core framework (Ewels et al., 2020; Langer et al., 2025)"
_FW_REF_KO = "nf-core 프레임워크 (Ewels et al., 2020; Langer et al., 2025)"

# Verified citations for all 48 base nf-core pipelines:
# key -> (short_en, short_ko, primary_doi, zenodo_doi, citation_type, full_bib_plain, full_bib_md)
PIPELINE_CITATIONS: dict[str, tuple[str, str, str, str, str, str, str]] = {
    "ampliseq": (
        "Straub et al. (2020), doi:10.3389/fmicb.2020.550420",
        "Straub et al. (2020), doi:10.3389/fmicb.2020.550420",
        "10.3389/fmicb.2020.550420",
        "10.5281/zenodo.1493841",
        "Peer-reviewed article",
        "Straub D, Blackwell N, Langarica-Fuentes A et al. Interpretations of environmental microbial community studies are biased by the selected 16S rRNA (gene) amplicon sequencing pipeline. Front Microbiol 2020;11:550420. doi:10.3389/fmicb.2020.550420",
        "Straub D, Blackwell N, Langarica-Fuentes A *et al*. Interpretations of environmental microbial community studies are biased by the selected 16S rRNA (gene) amplicon sequencing pipeline. *Front Microbiol* 2020;**11**:550420. doi:10.3389/fmicb.2020.550420",
    ),
    "detaxizer": (
        "Seidel et al. (2025), doi:10.1093/nargab/lqaf125",
        "Seidel et al. (2025), doi:10.1093/nargab/lqaf125",
        "10.1093/nargab/lqaf125",
        "10.5281/zenodo.10877147",
        "Peer-reviewed article",
        "Seidel J, Kaipf C, Straub D et al. nf-core/detaxizer: a benchmarking study for decontamination from human sequences. NAR Genom Bioinform 2025;7:lqaf125. doi:10.1093/nargab/lqaf125",
        "Seidel J, Kaipf C, Straub D *et al*. nf-core/detaxizer: a benchmarking study for decontamination from human sequences. *NAR Genom Bioinform* 2025;**7**:lqaf125. doi:10.1093/nargab/lqaf125",
    ),
    "funcprofiler": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.22878312", "Software archive (Zenodo)", "", ""),
    "funcscan": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.7643099", "Software archive (Zenodo)", "", ""),
    "kmermaid": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.4143939", "Software archive (Zenodo)", "", ""),
    "mag": (
        "Krakau et al. (2022), doi:10.1093/nargab/lqac007",
        "Krakau et al. (2022), doi:10.1093/nargab/lqac007",
        "10.1093/nargab/lqac007",
        "10.5281/zenodo.3589527",
        "Peer-reviewed article",
        "Krakau S, Straub D, Gourlé H et al. nf-core/mag: a best-practice pipeline for metagenome hybrid assembly and binning. NAR Genom Bioinform 2022;4:lqac007. doi:10.1093/nargab/lqac007",
        "Krakau S, Straub D, Gourlé H *et al*. nf-core/mag: a best-practice pipeline for metagenome hybrid assembly and binning. *NAR Genom Bioinform* 2022;**4**:lqac007. doi:10.1093/nargab/lqac007",
    ),
    "metatdenovo": (
        "Di Leo et al. (2025), doi:10.7717/peerj.20328",
        "Di Leo et al. (2025), doi:10.7717/peerj.20328",
        "10.7717/peerj.20328",
        "10.5281/zenodo.10666590",
        "Peer-reviewed article",
        "Di Leo D, Nilsson E, Krinos A et al. The Nextflow nf-core/metatdenovo pipeline for reproducible annotation of metatranscriptomes, and more. PeerJ 2025;13:e20328. doi:10.7717/peerj.20328",
        "Di Leo D, Nilsson E, Krinos A *et al*. The Nextflow nf-core/metatdenovo pipeline for reproducible annotation of metatranscriptomes, and more. *PeerJ* 2025;**13**:e20328. doi:10.7717/peerj.20328",
    ),
    "taxprofiler": (
        "Stamouli et al. (2023) bioRxiv, doi:10.1101/2023.10.20.563221",
        "Stamouli et al. (2023) bioRxiv, doi:10.1101/2023.10.20.563221",
        "10.1101/2023.10.20.563221",
        "10.5281/zenodo.7728364",
        "Preprint",
        "Stamouli S, Beber ME, Normark T et al. nf-core/taxprofiler: highly parallelised and flexible pipeline for metagenomic taxonomic classification and profiling. bioRxiv 2023. doi:10.1101/2023.10.20.563221",
        "Stamouli S, Beber ME, Normark T *et al*. nf-core/taxprofiler: highly parallelised and flexible pipeline for metagenomic taxonomic classification and profiling. *bioRxiv* 2023. doi:10.1101/2023.10.20.563221",
    ),
    "viralrecon": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.3901628", "Software archive (Zenodo)", "", ""),
    "cageseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.4095105", "Software archive (Zenodo)", "", ""),
    "clipseq": (
        "West et al. (2023), doi:10.12688/wellcomeopenres.19453.1",
        "West et al. (2023), doi:10.12688/wellcomeopenres.19453.1",
        "10.12688/wellcomeopenres.19453.1",
        "10.5281/zenodo.4723016",
        "Peer-reviewed article",
        "West C, Capitanchik C, Cheshire C et al. nf-core/clipseq - a robust Nextflow pipeline for comprehensive CLIP data analysis. Wellcome Open Res 2023;8:286. doi:10.12688/wellcomeopenres.19453.1",
        "West C, Capitanchik C, Cheshire C *et al*. nf-core/clipseq - a robust Nextflow pipeline for comprehensive CLIP data analysis. *Wellcome Open Res* 2023;**8**:286. doi:10.12688/wellcomeopenres.19453.1",
    ),
    "denovotranscript": (
        "Bhojwani et al. (2025), doi:10.1002/cpz1.70248",
        "Bhojwani et al. (2025), doi:10.1002/cpz1.70248",
        "10.1002/cpz1.70248",
        "10.5281/zenodo.13324371",
        "Peer-reviewed article",
        "Bhojwani A, Little T, Hyde C et al. nf-core/denovotranscript: a workflow for de novo transcriptome assembly and quantification of paired-end short reads from bulk RNA-seq. Curr Protoc 2025;5:e70248. doi:10.1002/cpz1.70248",
        "Bhojwani A, Little T, Hyde C *et al*. nf-core/denovotranscript: a workflow for de novo transcriptome assembly and quantification of paired-end short reads from bulk RNA-seq. *Curr Protoc* 2025;**5**:e70248. doi:10.1002/cpz1.70248",
    ),
    "differentialabundance": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.7568000", "Software archive (Zenodo)", "", ""),
    "dualrnaseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.4540718", "Software archive (Zenodo)", "", ""),
    "nascent": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.7245273", "Software archive (Zenodo)", "", ""),
    "riboseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.10966364", "Software archive (Zenodo)", "", ""),
    "rnafusion": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.3946477", "Software archive (Zenodo)", "", ""),
    "rnaseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.1400710", "Software archive (Zenodo)", "", ""),
    "rnasplice": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.8424632", "Software archive (Zenodo)", "", ""),
    "slamseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.3826585", "Software archive (Zenodo)", "", ""),
    "smrnaseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.3456879", "Software archive (Zenodo)", "", ""),
    "atacseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.2634132", "Software archive (Zenodo)", "", ""),
    "chipseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.3240506", "Software archive (Zenodo)", "", ""),
    "crisprseq": (
        "Mir-Pedrol et al. (2026), doi:10.1093/nargab/lqaf214",
        "Mir-Pedrol et al. (2026), doi:10.1093/nargab/lqaf214",
        "10.1093/nargab/lqaf214",
        "10.5281/zenodo.7598496",
        "Peer-reviewed article",
        "Mir-Pedrol J, Kuhlburger L, Sanvicente-García M et al. nf-core/crisprseq: a versatile pipeline for comprehensive analysis of CRISPR gene editing and screening assays. NAR Genom Bioinform 2026;8:lqaf214. doi:10.1093/nargab/lqaf214",
        "Mir-Pedrol J, Kuhlburger L, Sanvicente-García M *et al*. nf-core/crisprseq: a versatile pipeline for comprehensive analysis of CRISPR gene editing and screening assays. *NAR Genom Bioinform* 2026;**8**:lqaf214. doi:10.1093/nargab/lqaf214",
    ),
    "cutandrun": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.5653535", "Software archive (Zenodo)", "", ""),
    "hic": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.2669512", "Software archive (Zenodo)", "", ""),
    "hicar": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.6499091", "Software archive (Zenodo)", "", ""),
    "methylseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.1343417", "Software archive (Zenodo)", "", ""),
    "mnaseseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.6581372", "Software archive (Zenodo)", "", ""),
    "bactmap": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.4743799", "Software archive (Zenodo)", "", ""),
    "eager": (
        "Fellows Yates et al. (2021), doi:10.7717/peerj.10947",
        "Fellows Yates et al. (2021), doi:10.7717/peerj.10947",
        "10.7717/peerj.10947",
        "10.5281/zenodo.3698082",
        "Peer-reviewed article",
        "Fellows Yates JA, Lamnidis TC, Borry M et al. Reproducible, portable, and efficient ancient genome reconstruction with nf-core/eager. PeerJ 2021;9:e10947. doi:10.7717/peerj.10947",
        "Fellows Yates JA, Lamnidis TC, Borry M *et al*. Reproducible, portable, and efficient ancient genome reconstruction with nf-core/eager. *PeerJ* 2021;**9**:e10947. doi:10.7717/peerj.10947",
    ),
    "rnavar": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.6669636", "Software archive (Zenodo)", "", ""),
    "sarek": (
        "Garcia et al. (2020), doi:10.12688/f1000research.16665.2; Hanssen et al. (2024), doi:10.1093/nargab/lqae031",
        "Garcia et al. (2020), doi:10.12688/f1000research.16665.2; Hanssen et al. (2024), doi:10.1093/nargab/lqae031",
        "10.12688/f1000research.16665.2; 10.1093/nargab/lqae031",
        "10.5281/zenodo.3476425",
        "Peer-reviewed article",
        "Garcia M, Juhos S, Larsson M et al. Sarek: a portable workflow for whole-genome sequencing analysis of germline and somatic variants. F1000Res 2020;9:63. doi:10.12688/f1000research.16665.2; Hanssen F, Garcia MU, Folkersen L et al. Scalable and efficient DNA sequencing analysis on different compute infrastructures aiding variant discovery. NAR Genom Bioinform 2024;6:lqae031. doi:10.1093/nargab/lqae031",
        "Garcia M, Juhos S, Larsson M *et al*. Sarek: a portable workflow for whole-genome sequencing analysis of germline and somatic variants. *F1000Res* 2020;**9**:63. doi:10.12688/f1000research.16665.2; Hanssen F, Garcia MU, Folkersen L *et al*. Scalable and efficient DNA sequencing analysis on different compute infrastructures aiding variant discovery. *NAR Genom Bioinform* 2024;**6**:lqae031. doi:10.1093/nargab/lqae031",
    ),
    "bacass": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.2669428", "Software archive (Zenodo)", "", ""),
    "genomeassembler": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.14986998", "Software archive (Zenodo)", "", ""),
    "genomeqc": (
        "Wyatt et al. (2026) bioRxiv, doi:10.64898/2026.08.20.745971",
        "Wyatt et al. (2026) bioRxiv, doi:10.64898/2026.08.20.745971",
        "10.64898/2026.08.20.745971",
        "10.5281/zenodo.22226848",
        "Preprint",
        "Wyatt CDR, Duarte Frutos F, Turner SD et al. nf-core/genomeqc: a best-practice pipeline for comparing genome and assembly quality. bioRxiv 2026. doi:10.64898/2026.08.20.745971",
        "Wyatt CDR, Duarte Frutos F, Turner SD *et al*. nf-core/genomeqc: a best-practice pipeline for comparing genome and assembly quality. *bioRxiv* 2026. doi:10.64898/2026.08.20.745971",
    ),
    "multiplesequencealign": (
        "Santus et al. (2025), doi:10.1093/nargab/lqaf104",
        "Santus et al. (2025), doi:10.1093/nargab/lqaf104",
        "10.1093/nargab/lqaf104",
        "10.5281/zenodo.13889386",
        "Peer-reviewed article",
        "Santus L, Espinosa-Carrasco J, Rauschning L et al. An nf-core framework for the systematic comparison of alternative modeling tools: the multiple sequence alignment case study. NAR Genom Bioinform 2025;7:lqaf104. doi:10.1093/nargab/lqaf104",
        "Santus L, Espinosa-Carrasco J, Rauschning L *et al*. An nf-core framework for the systematic comparison of alternative modeling tools: the multiple sequence alignment case study. *NAR Genom Bioinform* 2025;**7**:lqaf104. doi:10.1093/nargab/lqaf104",
    ),
    "pairgenomealign": (
        "Plessy et al. (2026) bioRxiv, doi:10.64898/2026.11.18.767494",
        "Plessy et al. (2026) bioRxiv, doi:10.64898/2026.11.18.767494",
        "10.64898/2026.11.18.767494",
        "10.5281/zenodo.13910535",
        "Preprint",
        "Plessy C, Mahdi M, Fujita T et al. nf-core/pairgenomealign: a scalable pipeline for pairwise whole-genome alignment. bioRxiv 2026. doi:10.64898/2026.11.18.767494",
        "Plessy C, Mahdi M, Fujita T *et al*. nf-core/pairgenomealign: a scalable pipeline for pairwise whole-genome alignment. *bioRxiv* 2026. doi:10.64898/2026.11.18.767494",
    ),
    "pangenome": (
        "Heumos et al. (2024), doi:10.1093/bioinformatics/btae609",
        "Heumos et al. (2024), doi:10.1093/bioinformatics/btae609",
        "10.1093/bioinformatics/btae609",
        "10.5281/zenodo.8202636",
        "Peer-reviewed article",
        "Heumos S, Heuer ML, Hanssen F et al. Cluster-efficient pangenome graph construction with nf-core/pangenome. Bioinformatics 2024;40:btae609. doi:10.1093/bioinformatics/btae609",
        "Heumos S, Heuer ML, Hanssen F *et al*. Cluster-efficient pangenome graph construction with nf-core/pangenome. *Bioinformatics* 2024;**40**:btae609. doi:10.1093/bioinformatics/btae609",
    ),
    "isoseq": (
        "Guizard et al. (2023), doi:10.1093/bioinformatics/btad150",
        "Guizard et al. (2023), doi:10.1093/bioinformatics/btad150",
        "10.1093/bioinformatics/btad150",
        "10.5281/zenodo.13694618",
        "Peer-reviewed article",
        "Guizard S, Miedzinska K, Smith J et al. nf-core/isoseq: simple gene and isoform annotation with PacBio Iso-Seq long-read sequencing. Bioinformatics 2023;39:btad150. doi:10.1093/bioinformatics/btad150",
        "Guizard S, Miedzinska K, Smith J *et al*. nf-core/isoseq: simple gene and isoform annotation with PacBio Iso-Seq long-read sequencing. *Bioinformatics* 2023;**39**:btad150. doi:10.1093/bioinformatics/btad150",
    ),
    "nanoseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.3697959", "Software archive (Zenodo)", "", ""),
    "bamtofastq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.4710628", "Software archive (Zenodo)", "", ""),
    "fastqrepair": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.14796348", "Software archive (Zenodo)", "", ""),
    "readsimulator": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.10622410", "Software archive (Zenodo)", "", ""),
    "scnanoseq": (
        "Trull et al. (2025), doi:10.1093/bioinformatics/btaf487",
        "Trull et al. (2025), doi:10.1093/bioinformatics/btaf487",
        "10.1093/bioinformatics/btaf487",
        "10.5281/zenodo.13899279",
        "Peer-reviewed article",
        "Trull A, Worthey EA, Ianov L. scnanoseq: an nf-core pipeline for Oxford Nanopore single-cell RNA-sequencing. Bioinformatics 2025;41:btaf487. doi:10.1093/bioinformatics/btaf487",
        "Trull A, Worthey EA, Ianov L. scnanoseq: an nf-core pipeline for Oxford Nanopore single-cell RNA-sequencing. *Bioinformatics* 2025;**41**:btaf487. doi:10.1093/bioinformatics/btaf487",
    ),
    "scrnaseq": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.3568187", "Software archive (Zenodo)", "", ""),
    "seqinspector": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.18757486", "Software archive (Zenodo)", "", ""),
    "proteinfold": (_FW_REF_EN, _FW_REF_KO, "", "10.5281/zenodo.7629996", "Software archive (Zenodo)", "", ""),
}

PIPELINE_RELEASES: dict[str, str] = {
    "ampliseq": "3.1.0",
    "atacseq": "2.1.2",
    "bacass": "2.7.0",
    "bactmap": "1.0.0",
    "bamtofastq": "2.2.1",
    "cageseq": "1.0.2",
    "chipseq": "2.1.0",
    "clipseq": "1.0.0",
    "crisprseq": "2.3.0",
    "cutandrun": "3.2.2",
    "denovotranscript": "1.2.1",
    "detaxizer": "1.4.0",
    "differentialabundance": "2.0.0",
    "dualrnaseq": "1.0.0",
    "eager": "2.5.3",
    "fastqrepair": "1.1.1",
    "funcprofiler": "1.0.0",
    "funcscan": "4.0.0",
    "genomeassembler": "2.0.1",
    "genomeqc": "1.0.1",
    "hic": "3.0.0",
    "hicar": "1.0.0",
    "isoseq": "3.0.1",
    "kmermaid": "0.1.0-alpha",
    "mag": "5.5.0",
    "metatdenovo": "2.0.0",
    "methylseq": "4.2.0",
    "mnaseseq": "1.0.0",
    "multiplesequencealign": "1.1.1",
    "nanoseq": "3.1.0",
    "nascent": "2.3.0",
    "pairgenomealign": "3.0.5",
    "pangenome": "1.1.3",
    "proteinfold": "2.0.0",
    "readsimulator": "1.0.1",
    "riboseq": "2.0.0",
    "rnafusion": "4.2.0",
    "rnaseq": "3.28.0",
    "rnasplice": "2.0.1",
    "rnavar": "1.3.0",
    "sarek": "3.12.0",
    "scnanoseq": "1.3.0",
    "scrnaseq": "4.2.0",
    "seqinspector": "1.1.2",
    "slamseq": "1.0.0",
    "smrnaseq": "2.4.1",
    "taxprofiler": "2.0.1",
    "viralrecon": "3.0.0",
}


def _md_escape(value: object) -> str:
    text = " ".join(str(value).split())
    return text.replace("|", r"\|")


def _extract_direct_tool_calls(tree: ast.AST) -> list[tuple[str, str | None]]:
    tools: list[tuple[str, str | None]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = (
            node.func.id
            if isinstance(node.func, ast.Name)
            else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
        )
        if fn in ("require_tool", "find_tool", "_executable"):
            arg0 = node.args[0] if node.args else None
            arg1 = node.args[1] if len(node.args) > 1 else None
            for kw in node.keywords:
                if kw.arg in ("executable", "name", "tool"):
                    arg0 = kw.value
                elif kw.arg in ("bioconda_pkg", "required_pkg", "requested_env"):
                    arg1 = kw.value
            t_val = arg0.value if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str) else None
            p_val = arg1.value if isinstance(arg1, ast.Constant) and isinstance(arg1.value, str) else None
            if t_val and (t_val, p_val) not in tools:
                tools.append((t_val, p_val))
        elif fn == "_spades_run" and len(node.args) >= 2:
            arg1 = node.args[1]
            if isinstance(arg1, ast.Constant) and isinstance(arg1.value, str):
                pair = (arg1.value, None)
                if pair not in tools:
                    tools.append(pair)
    return tools


def _build_module_helper_tool_map(module_names: set[str]) -> dict[str, dict[str, list[tuple[str, str | None]]]]:
    mod_helper_tools: dict[str, dict[str, list[tuple[str, str | None]]]] = {}
    for mname in sorted(module_names):
        mod = sys.modules[mname]
        mtree = ast.parse(inspect.getsource(mod))
        funcs = {item.name: item for item in mtree.body if isinstance(item, ast.FunctionDef)}
        hmap: dict[str, list[tuple[str, str | None]]] = {
            fname: _extract_direct_tool_calls(fdef) for fname, fdef in funcs.items()
        }
        # Propagate tool dependencies across module helper functions to fixed point.
        changed = True
        while changed:
            changed = False
            for fname, fdef in funcs.items():
                cur = list(hmap[fname])
                for node in ast.walk(fdef):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in hmap:
                        for pair in hmap[node.func.id]:
                            if pair not in cur:
                                cur.append(pair)
                                changed = True
                hmap[fname] = cur
        mod_helper_tools[mname] = {k: v for k, v in hmap.items() if v}
    return mod_helper_tools


def collect_workflow_rows() -> list[dict]:
    domain_lookup = {
        raw_dom: (idx, en_dom, ko_dom, expected)
        for idx, (raw_dom, en_dom, ko_dom, expected) in enumerate(DOMAIN_ORDER)
    }
    wf_paths = sorted((ROOT / "workflows").glob("nfcore_*.json"))
    rows: list[dict] = []
    counts: Counter[tuple[str, str]] = Counter()

    for wf_path in wf_paths:
        data = json.loads(wf_path.read_text(encoding="utf-8"))
        wf_id = wf_path.stem
        extra = data.get("extra") or {}
        cb = extra.get("comfybio") or {}
        raw_dom = cb["domain"]
        if raw_dom not in domain_lookup:
            raise KeyError(f"Unknown workflow domain {raw_dom!r} in {wf_path.name}")
        dom_rank, en_dom, ko_dom, _ = domain_lookup[raw_dom]

        nfcore_pipeline = cb["nfcore_pipeline"]
        base_key = nfcore_pipeline.split("/")[-1]
        if base_key not in PIPELINE_CITATIONS:
            raise KeyError(f"Missing citation entry for base pipeline {base_key!r}")
        if base_key not in PIPELINE_RELEASES:
            raise KeyError(f"Missing release tag for base pipeline {base_key!r}")
        ref_release = PIPELINE_RELEASES[base_key]
        ref_en, ref_ko, primary_doi, zenodo_doi, cit_type, _, _ = PIPELINE_CITATIONS[base_key]
        assert zenodo_doi.startswith("10.5281/zenodo."), f"Invalid Zenodo DOI for {base_key}: {zenodo_doi}"

        base_stem = "nfcore_" + base_key
        is_branch = wf_id != base_stem
        wf_type_en = "Branch" if is_branch else "Base"
        wf_type_ko = "분기" if is_branch else "기본"
        counts[(raw_dom, wf_type_en)] += 1

        def _node_pos_key(node: dict) -> tuple[float, float, int]:
            pos = node.get("pos")
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                return (float(pos[0]), float(pos[1]), int(node.get("id") or 0))
            if isinstance(pos, dict):
                return (float(pos.get("0", 0)), float(pos.get("1", 0)), int(node.get("id") or 0))
            return (0.0, 0.0, int(node.get("id") or 0))

        analysis_nodes = [n for n in (data.get("nodes") or []) if n.get("type") in NODE_CLASS_MAPPINGS]
        linked_ids: set[int] = set()
        for link in data.get("links") or []:
            if isinstance(link, (list, tuple)) and len(link) >= 4:
                linked_ids.add(int(link[1]))
                linked_ids.add(int(link[3]))
        disc_count = sum(1 for n in analysis_nodes if int(n.get("id") or -1) not in linked_ids)
        bio_nodes = [n.get("type") for n in analysis_nodes]
        type_counts = Counter(bio_nodes)
        ordered_nodes: list[str] = []
        seen_nodes: set[str] = set()
        for node in sorted(analysis_nodes, key=_node_pos_key):
            ntype = node.get("type")
            if ntype and ntype not in seen_nodes:
                seen_nodes.add(ntype)
                cnt = type_counts[ntype]
                ordered_nodes.append(f"{ntype} (×{cnt})" if cnt > 1 else ntype)

        conda_env_spec = cb["conda_env_spec"]
        steps = ", ".join(ordered_nodes)
        assert ("FastQC" in steps) == ("FastQC" in bio_nodes), f"FastQC mismatch in {wf_id}"
        assert ("MultiQC" in steps) == ("MultiQC" in bio_nodes), f"MultiQC mismatch in {wf_id}"

        rows.append(
            {
                "domain_rank": dom_rank,
                "workflow_id": wf_id,
                "domain_en": en_dom,
                "domain_ko": ko_dom,
                "nfcore_pipeline": nfcore_pipeline,
                "base_key": base_key,
                "ref_release": ref_release,
                "type_en": wf_type_en,
                "type_ko": wf_type_ko,
                "node_count": len(bio_nodes),
                "conda_env_spec": conda_env_spec,
                "steps": steps,
                "ref_en": ref_en,
                "ref_ko": ref_ko,
                "primary_doi": primary_doi,
                "zenodo_doi": zenodo_doi,
                "cit_type": cit_type,
                "bio_nodes": bio_nodes,
                "disconnected_count": disc_count,
            }
        )

    rows.sort(key=lambda r: (r["domain_rank"], 0 if r["type_en"] == "Base" else 1, r["workflow_id"]))

    assert len(rows) == 62, f"Expected 62 nf-core workflows, got {len(rows)}"
    assert sum(1 for r in rows if r["type_en"] == "Base") == 48
    assert sum(1 for r in rows if r["type_en"] == "Branch") == 14
    assert len({r["base_key"] for r in rows}) == 48
    for raw_dom, _, _, (exp_base, exp_branch) in DOMAIN_ORDER:
        got = (counts[(raw_dom, "Base")], counts[(raw_dom, "Branch")])
        assert got == (exp_base, exp_branch), f"Domain {raw_dom} count mismatch: got {got}, expected {(exp_base, exp_branch)}"

    return rows


def collect_workflow_ref_rows() -> list[dict[str, str]]:
    ref_rows: list[dict[str, str]] = list(FRAMEWORK_REFERENCES)
    for base_key in sorted(PIPELINE_CITATIONS):
        _, _, primary_doi, zenodo_doi, cit_type, full_plain, full_md = PIPELINE_CITATIONS[base_key]
        url = f"https://nf-co.re/{base_key}"
        if not full_plain:
            full_plain = f"nf-core community. nf-core/{base_key} software archive (cite Ewels et al., 2020 and Langer et al., 2025). Zenodo, doi:{zenodo_doi}"
            full_md = f"nf-core community. nf-core/{base_key} software archive (cite Ewels *et al.*, 2020 and Langer *et al.*, 2025). Zenodo, doi:{zenodo_doi}"
        ref_rows.append(
            {
                "pipeline": f"nf-core/{base_key}",
                "ref_release": PIPELINE_RELEASES[base_key],
                "type": cit_type,
                "full_ref": full_plain,
                "full_ref_md": full_md,
                "primary_doi": primary_doi if primary_doi else "Framework (Ewels et al., 2020; Langer et al., 2025)",
                "zenodo_doi": zenodo_doi,
                "url": url,
            }
        )
    assert len(ref_rows) == 50, f"Expected 50 workflow reference rows (2 framework + 48 pipelines), got {len(ref_rows)}"
    return ref_rows


def collect_node_rows(wf_rows: list[dict]) -> list[dict]:
    module_lookup = {stage: (idx, en_mod, ko_mod) for idx, (stage, en_mod, ko_mod) in enumerate(MODULE_ORDER)}
    wf_usage: Counter[str] = Counter()
    for wf in wf_rows:
        for node_type in set(wf["bio_nodes"]):
            wf_usage[node_type] += 1

    mod_helper_tools = _build_module_helper_tool_map({cls.__module__ for cls in NODE_CLASS_MAPPINGS.values()})
    rows: list[dict] = []

    for cname, cls in NODE_CLASS_MAPPINGS.items():
        stage = NODE_STAGE_MAPPINGS[cname]
        if stage not in module_lookup:
            raise KeyError(f"Unknown node stage {stage!r} for {cname}")
        mod_rank, mod_en, mod_ko = module_lookup[stage]

        ctree = ast.parse(inspect.getsource(cls))
        tools = _extract_direct_tool_calls(ctree)
        hmap = mod_helper_tools[cls.__module__]
        for node in ast.walk(ctree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in hmap:
                for pair in hmap[node.func.id]:
                    if pair not in tools:
                        tools.append(pair)

        # Omit redundant ('Rscript', 'r-base') fallback when a specific Bioconductor/R package is also declared.
        if any(t == "Rscript" and p and p.lower() != "r-base" for t, p in tools):
            tools = [(t, p) for t, p in tools if not (t == "Rscript" and p and p.lower() == "r-base")]

        if not tools:
            wrapped_en = "Python (stdlib)"
            wrapped_ko = "Python (표준 라이브러리)"
            env_en = "None (host Python)"
            env_ko = "없음 (호스트 Python)"
        else:
            tool_labels: list[str] = []
            envs: list[str] = []
            for t, p in tools:
                if t == "Rscript" and not p and cname in _RSCRIPT_IMPLICIT_PKGS:
                    lbl = f"Rscript ({_RSCRIPT_IMPLICIT_PKGS[cname]})"
                elif t in ("Rscript", "python") and p:
                    lbl = f"{t} ({p})"
                else:
                    lbl = t
                if lbl not in tool_labels:
                    tool_labels.append(lbl)

                resolved_env = None
                if t in ("Rscript", "python") and p and p.lower() in cr.PACKAGE_ENV_MAPPINGS:
                    resolved_env = cr.PACKAGE_ENV_MAPPINGS[p.lower()]
                elif t in cr.DEFAULT_TOOL_ENV_MAPPINGS:
                    resolved_env = cr.DEFAULT_TOOL_ENV_MAPPINGS[t]
                assert resolved_env, f"Unmapped default Conda env for node {cname}: {(t, p)}"
                if resolved_env not in envs:
                    envs.append(resolved_env)

            wrapped_en = ", ".join(tool_labels)
            wrapped_ko = wrapped_en
            env_en = ", ".join(envs)
            env_ko = env_en

        rows.append(
            {
                "module_rank": mod_rank,
                "module_en": mod_en,
                "module_ko": mod_ko,
                "node_class": cname,
                "display_name": NODE_DISPLAY_NAME_MAPPINGS.get(cname, cname),
                "wrapped_en": wrapped_en,
                "wrapped_ko": wrapped_ko,
                "default_env_en": env_en,
                "default_env_ko": env_ko,
                "wf_count": wf_usage[cname],
            }
        )

    rows.sort(key=lambda r: (r["module_rank"], r["node_class"]))
    assert len(rows) == len(NODE_CLASS_MAPPINGS), f"Expected {len(NODE_CLASS_MAPPINGS)} nodes, got {len(rows)}"
    return rows


def parse_table_s3_markdown() -> tuple[str, list[str], list[list[str]], str]:
    s3_path = ROOT / "supplementary_table_s3_wms_comparison_en.md"
    lines = s3_path.read_text(encoding="utf-8").splitlines()
    title = ""
    table_lines: list[str] = []
    footnote = ""
    for line in lines:
        s = line.strip()
        if s.startswith("# "):
            title = s[2:].strip()
        elif s.startswith("|"):
            table_lines.append(s)
        elif s.startswith(">"):
            footnote = s.lstrip("> ").strip()

    assert len(table_lines) >= 3, "Failed to parse Table S3 markdown rows"

    def _split_row(md_row: str) -> list[str]:
        cells = [c.strip() for c in md_row.strip("|").split("|")]
        return [c.replace("**", "").replace("`", "").strip() for c in cells]

    headers = _split_row(table_lines[0])
    # Skip line 1 separator (`| --- | ...`)
    data_rows = [_split_row(r) for r in table_lines[2:]]
    footnote = footnote.replace("**", "").replace("`", "").strip()
    return title, headers, data_rows, footnote


def _disconnected_summary(wf_rows: list[dict]) -> tuple[int, list[str]]:
    wfs = sorted(r["workflow_id"].removeprefix("nfcore_") for r in wf_rows if r.get("disconnected_count", 0) > 0)
    total = sum(int(r.get("disconnected_count", 0)) for r in wf_rows)
    return total, wfs


def write_markdown_tables(wf_rows: list[dict], node_rows: list[dict], ref_rows: list[dict]) -> None:
    fw_refs = [r for r in ref_rows if r["type"] == "Framework"]
    pub_refs = [r for r in ref_rows if r["type"] in ("Peer-reviewed article", "Preprint")]
    all_pipe_refs = [r for r in ref_rows if r["type"] != "Framework"]
    disc_total, disc_wfs = _disconnected_summary(wf_rows)
    disc_wf_md = ", ".join(f"`{w}`" for w in disc_wfs)

    def _split_sarek(md_bib: str) -> list[str]:
        # Split combined Garcia / Hanssen string into distinct bibliography entries cleanly.
        if "; Hanssen F" in md_bib:
            a, b = md_bib.split("; Hanssen F", 1)
            return [a.strip(), "Hanssen F" + b.strip()]
        return [md_bib]

    # S1 English
    s1_en_lines = [
        "# Supplementary Table S1. Complete catalog of the 62 nf-core workflows modularized in ComfyBIO",
        "",
        "Each workflow graph in `workflows/nfcore_*.json` ships pre-populated with relative paths to bundled lightweight test datasets (`data/download_all_workflow_data.py`). Every graph consists exclusively of registered ComfyBIO analysis nodes (outputs are exposed in the integrated All Results modal without standalone path-preview utility nodes), `Actual Nodes in Graph` lists the unique ComfyBIO analysis node classes present in each workflow JSON ordered across the canvas, and `Ref. Release` denotes the reference upstream nf-core release tag.",
        "",
        "| Workflow ID | Analysis Domain | Base nf-core Pipeline | Ref. Release | Type | Nodes | Conda Environment Spec | Actual Nodes in Graph | Pipeline Reference | Zenodo DOI |",
        "| --- | --- | --- | --- | --- | ---: | --- | --- | --- | --- |",
    ]
    for r in wf_rows:
        s1_en_lines.append(
            f"| `{_md_escape(r['workflow_id'])}` | {_md_escape(r['domain_en'])} | `{_md_escape(r['nfcore_pipeline'])}` | `{_md_escape(r['ref_release'])}` | {r['type_en']} | {r['node_count']} | `{_md_escape(r['conda_env_spec'])}` | {_md_escape(r['steps'])} | {_md_escape(r['ref_en'])} | `{_md_escape(r['zenodo_doi'])}` |"
        )
    s1_en_lines.extend(
        [
            "",
            f"> **Summary:** 62 nf-core-derived workflows across 11 analysis domains (**48 Base** pipelines and **14 Branch** protocol/read-type variants), covering all 48 base nf-core repositories via peer-reviewed pipeline papers, preprints, framework citations and Zenodo software archives. When a node class appears more than once in the same workflow (e.g., pre- and post-processing stages), its multiplicity is shown as `(×N)`. Across {len(disc_wfs)} workflows ({disc_wf_md}), {disc_total} standalone parallel QC/summary/utility nodes intentionally have zero edges and execute independently on the shared folder input.",
            "",
            "## Supplementary References: Modularized nf-core Workflows",
            "",
            "### Core nf-core framework",
            "",
        ]
    )
    for r in fw_refs:
        s1_en_lines.append(f"- {r['full_ref_md']} ({r['url']})")
    s1_en_lines.extend(["", "### Pipeline-specific peer-reviewed publications and preprints", ""])
    pub_entries_en: list[str] = []
    for r in pub_refs:
        for entry in _split_sarek(r["full_ref_md"]):
            tag = "[Preprint] " if r["type"] == "Preprint" else ""
            pub_entries_en.append((entry, f"- {tag}**`{r['pipeline']}`**: {entry}"))
    pub_entries_en.sort(key=lambda item: item[0].lower())
    s1_en_lines.extend(item[1] for item in pub_entries_en)
    s1_en_lines.extend(["", "### Complete nf-core pipeline software archives (48 base pipelines)", ""])
    for r in all_pipe_refs:
        s1_en_lines.append(f"- **`{r['pipeline']}`**: Zenodo doi:{r['zenodo_doi']} ({r['url']})")
    s1_en_lines.append("")
    (ROOT / "supplementary_table_s1_workflow_catalog_en.md").write_text("\n".join(s1_en_lines), encoding="utf-8")

    # S1 Korean
    s1_ko_lines = [
        "# 보충표 S1. ComfyBIO에서 모듈화한 62종 nf-core 워크플로우 전체 목록",
        "",
        "`workflows/nfcore_*.json` 각 그래프에는 경량 번들 테스트 데이터(`data/download_all_workflow_data.py`)를 가리키는 상대 경로가 미리 설정되어 있다. 모든 노드의 출력이 통합 All Results 모달에 직접 표시되므로 별도 경로 미리보기 유틸리티 노드 없이 등록된 ComfyBIO 분석 노드만으로 그래프를 구성하였으며, `그래프 실제 노드 목록`은 각 워크플로우 JSON에 실제로 배치된 고유 분석 노드 클래스를 캔버스 순서대로 나열한 것이다. `참조 릴리스`는 각 기반 파이프라인의 공식 nf-core 참조 릴리스 태그를 나타낸다.",
        "",
        "| 워크플로우 ID | 분석 도메인 | 기반 nf-core 파이프라인 | 참조 릴리스 | 유형 | 노드 수 | Conda 환경 명세 | 그래프 실제 노드 목록 | 파이프라인 참고문헌 | Zenodo DOI |",
        "| --- | --- | --- | --- | --- | ---: | --- | --- | --- | --- |",
    ]
    for r in wf_rows:
        s1_ko_lines.append(
            f"| `{_md_escape(r['workflow_id'])}` | {_md_escape(r['domain_ko'])} | `{_md_escape(r['nfcore_pipeline'])}` | `{_md_escape(r['ref_release'])}` | {r['type_ko']} | {r['node_count']} | `{_md_escape(r['conda_env_spec'])}` | {_md_escape(r['steps'])} | {_md_escape(r['ref_ko'])} | `{_md_escape(r['zenodo_doi'])}` |"
        )
    s1_ko_lines.extend(
        [
            "",
            f"> **요약:** 11개 분석 도메인에 걸친 62종 nf-core 기반 워크플로우 (**기본 48종** + **프로토콜·리드 유형 분기 14종**). 48개 기반 파이프라인 전체에 대해 동료심사 논문, 프리프린트, 프레임워크 문헌 및 Zenodo 소프트웨어 DOI를 함께 수록하였다. 동일 워크플로우 내에서 두 번 이상 배치된 노드 클래스는 `(×N)`으로 표기하였으며, {len(disc_wfs)}종 워크플로우({disc_wf_md})의 {disc_total}개 독립 병렬 QC·요약 노드는 의도적으로 엣지 없이 동일 입력 폴더에서 병렬 실행된다.",
            "",
            "## 보충 참고문헌: 모듈화한 nf-core 워크플로우 전체 서지 (Supplementary References)",
            "",
            "### 핵심 nf-core 프레임워크",
            "",
        ]
    )
    for r in fw_refs:
        s1_ko_lines.append(f"- {r['full_ref_md']} ({r['url']})")
    s1_ko_lines.extend(["", "### 개별 파이프라인 동료심사 논문 및 프리프린트", ""])
    pub_entries_ko: list[tuple[str, str]] = []
    for r in pub_refs:
        for entry in _split_sarek(r["full_ref_md"]):
            tag = "[프리프린트] " if r["type"] == "Preprint" else ""
            pub_entries_ko.append((entry, f"- {tag}**`{r['pipeline']}`**: {entry}"))
    pub_entries_ko.sort(key=lambda item: item[0].lower())
    s1_ko_lines.extend(item[1] for item in pub_entries_ko)
    s1_ko_lines.extend(["", "### 전체 48개 nf-core 파이프라인 Zenodo 소프트웨어 아카이브", ""])
    for r in all_pipe_refs:
        s1_ko_lines.append(f"- **`{r['pipeline']}`**: Zenodo doi:{r['zenodo_doi']} ({r['url']})")
    s1_ko_lines.append("")
    (ROOT / "supplementary_table_s1_workflow_catalog.md").write_text("\n".join(s1_ko_lines), encoding="utf-8")

    # S2 English
    total_nodes = len(node_rows)
    s2_en_lines = [
        f"# Supplementary Table S2. Complete catalog of all {total_nodes} ComfyBIO nodes across {len(MODULE_ORDER)} functional modules",
        "",
        "| Functional Module | Node Class | Display Name | Wrapped Tool / Runtime | Default Conda Environment | Used in Workflows (of 62) |",
        "| --- | --- | --- | --- | --- | ---: |",
    ]
    for r in node_rows:
        env_cell = f"`{_md_escape(r['default_env_en'])}`" if not r["default_env_en"].startswith("None") else _md_escape(r["default_env_en"])
        s2_en_lines.append(
            f"| {_md_escape(r['module_en'])} | `{_md_escape(r['node_class'])}` | {_md_escape(r['display_name'])} | `{_md_escape(r['wrapped_en'])}` | {env_cell} | {r['wf_count']} |"
        )
    s2_en_lines.extend(
        [
            "",
            "> **Footnote:** During workflow execution, ComfyBIO first resolves tools within the active workflow's Conda environment and falls back to the node's default Conda environment specification (`engine/envs/<env>.yaml`) when executed standalone or outside a workflow-bound environment. Nodes implemented purely in Python (`CatFastq`, `ChopperFilter`, `AmpliseqSummaryReport`) run directly in ComfyUI's host Python runtime without external binaries.",
            "",
        ]
    )
    (ROOT / "supplementary_table_s2_node_catalog_en.md").write_text("\n".join(s2_en_lines), encoding="utf-8")

    # S2 Korean
    s2_ko_lines = [
        f"# 보충표 S2. {len(MODULE_ORDER)}개 기능 모듈별 ComfyBIO {total_nodes}개 노드 전체 카탈로그",
        "",
        "| 기능 모듈 | 노드 클래스 | 표시 이름 | 래핑 도구 / 런타임 | 기본 Conda 환경 | 사용 워크플로우 수 (62종 중) |",
        "| --- | --- | --- | --- | --- | ---: |",
    ]
    for r in node_rows:
        env_cell = f"`{_md_escape(r['default_env_ko'])}`" if not r["default_env_ko"].startswith("없음") else _md_escape(r["default_env_ko"])
        s2_ko_lines.append(
            f"| {_md_escape(r['module_ko'])} | `{_md_escape(r['node_class'])}` | {_md_escape(r['display_name'])} | `{_md_escape(r['wrapped_ko'])}` | {env_cell} | {r['wf_count']} |"
        )
    s2_ko_lines.extend(
        [
            "",
            "> **각주:** 워크플로우 실행 시 ComfyBIO는 활성 워크플로우에 지정된 Conda 환경에서 도구를 우선 탐색하며, 단독 실행이거나 해당 환경이 없을 경우 표에 기재된 노드 기본 Conda 환경 명세(`engine/envs/<env>.yaml`)를 사용합니다. 외부 바이너리 없이 표준 Python으로 동작하는 노드(`CatFastq`, `ChopperFilter`, `AmpliseqSummaryReport`)는 호스트 Python 런타임에서 직접 실행됩니다.",
            "",
        ]
    )
    (ROOT / "supplementary_table_s2_node_catalog.md").write_text("\n".join(s2_ko_lines), encoding="utf-8")


def _style_sheet(
    ws,
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list[object]],
    col_widths: list[int],
    footnote: str,
    *,
    center_cols: set[int] = (),
    bold_cols: set[int] = (),
) -> None:
    ncols = len(headers)
    thin = Side(style="thin", color="D9D9D9")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    zebra_fill = PatternFill(start_color="F7F9FC", end_color="F7F9FC", fill_type="solid")
    white_fill = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c1 = ws.cell(row=1, column=1, value=title)
    c1.font = Font(name="Arial", size=11, bold=True, color="1F4E78")
    c1.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 24

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
    c2 = ws.cell(row=2, column=1, value=subtitle)
    c2.font = Font(name="Arial", size=9, italic=True, color="595959")
    c2.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[2].height = 18

    for c_idx, h_text in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=c_idx, value=h_text)
        cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(
            horizontal="center" if c_idx in center_cols else "left",
            vertical="center",
            wrap_text=True,
        )
    ws.row_dimensions[3].height = 26

    for r_offset, row_vals in enumerate(rows):
        r_idx = 4 + r_offset
        fill = zebra_fill if (r_offset % 2 == 1) else white_fill
        max_lines = 1
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font = Font(name="Arial", size=9.5, bold=(c_idx in bold_cols), color="111111")
            cell.fill = fill
            cell.border = border
            cell.alignment = Alignment(
                horizontal="center" if c_idx in center_cols else "left",
                vertical="top",
                wrap_text=True,
            )
            text = str(val)
            width = max(col_widths[c_idx - 1] - 2, 10)
            est_lines = sum(max(1, (len(seg) + width - 1) // width) for seg in text.splitlines() or [""])
            max_lines = max(max_lines, est_lines)
        ws.row_dimensions[r_idx].height = max(18, min(14 * max_lines + 4, 140))

    last_data_row = 3 + len(rows)
    if footnote:
        fn_row = last_data_row + 2
        ws.merge_cells(start_row=fn_row, start_column=1, end_row=fn_row, end_column=ncols)
        fc = ws.cell(row=fn_row, column=1, value=footnote)
        fc.font = Font(name="Arial", size=9, italic=True, color="404040")
        fc.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
        total_w = sum(col_widths)
        est_fn_lines = max(1, (len(footnote) + max(total_w - 10, 40) - 1) // max(total_w - 10, 40))
        ws.row_dimensions[fn_row].height = 14 * est_fn_lines + 6

    for c_idx, w in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(c_idx)].width = w

    ws.freeze_panes = "A4"
    ws.auto_filter.ref = f"A3:{get_column_letter(ncols)}{last_data_row}"
    ws.views.sheetView[0].showGridLines = True


def write_excel_workbook(wf_rows: list[dict], node_rows: list[dict], ref_rows: list[dict]) -> None:
    wb = Workbook()

    # Sheet 1: Table S1 Workflows
    ws1 = wb.active
    ws1.title = "Table_S1_Workflows"
    s1_headers = [
        "Workflow ID",
        "Analysis Domain",
        "Base nf-core Pipeline",
        "Ref. Release",
        "Type",
        "Nodes",
        "Conda Environment Spec",
        "Actual Nodes in Graph",
        "Pipeline Reference",
        "Zenodo DOI",
    ]
    s1_data = [
        [
            r["workflow_id"],
            r["domain_en"],
            r["nfcore_pipeline"],
            r["ref_release"],
            r["type_en"],
            r["node_count"],
            r["conda_env_spec"],
            r["steps"],
            r["ref_en"],
            r["zenodo_doi"],
        ]
        for r in wf_rows
    ]
    disc_total, disc_wfs = _disconnected_summary(wf_rows)
    _style_sheet(
        ws1,
        "Supplementary Table S1. Complete catalog of the 62 nf-core workflows modularized in ComfyBIO",
        "Pre-configured workflow templates in workflows/nfcore_*.json (48 Base pipelines and 14 Branch variants) with upstream reference release tags, actual graph node sequences, pipeline references, and Zenodo DOIs.",
        s1_headers,
        s1_data,
        col_widths=[28, 30, 22, 13, 10, 9, 34, 58, 42, 26],
        footnote=f"Note: All 62 graphs include relative paths to bundled lightweight test datasets (data/download_all_workflow_data.py). Repeated node classes within a graph are annotated with (×N). {disc_total} standalone parallel QC/summary/utility nodes across {len(disc_wfs)} workflows intentionally have degree 0 and execute concurrently on the shared input folder. Full citations and URLs for all 48 base pipelines appear on the Workflow_References sheet.",
        center_cols={4, 5, 6},
        bold_cols={1},
    )

    # Sheet 2: Table S2 Nodes
    ws2 = wb.create_sheet("Table_S2_Nodes")
    s2_headers = [
        "Functional Module",
        "Node Class",
        "Display Name",
        "Wrapped Tool / Runtime",
        "Default Conda Environment",
        "Used in Workflows (of 62)",
    ]
    s2_data = [
        [
            r["module_en"],
            r["node_class"],
            r["display_name"],
            r["wrapped_en"],
            r["default_env_en"],
            r["wf_count"],
        ]
        for r in node_rows
    ]
    _style_sheet(
        ws2,
        f"Supplementary Table S2. Complete catalog of all {len(node_rows)} ComfyBIO nodes across {len(MODULE_ORDER)} functional modules",
        "Extracted directly from nodes/registry.py, node wrapper definitions, and bioflow/runtime/command_runner.py.",
        s2_headers,
        s2_data,
        col_widths=[24, 30, 42, 32, 26, 22],
        footnote="Footnote: During workflow execution, ComfyBIO first searches the active workflow's Conda environment and falls back to each node's default Conda environment specification (engine/envs/<env>.yaml) when run standalone. Pure Python nodes execute in the host Python runtime.",
        center_cols={6},
        bold_cols={2},
    )

    # Sheet 3: Table S3 WMS Comparison
    ws3 = wb.create_sheet("Table_S3_WMS_Comparison")
    s3_title, s3_headers, s3_data, s3_footnote = parse_table_s3_markdown()
    _style_sheet(
        ws3,
        s3_title,
        "Architecture and feature comparison against established scripted and graphical workflow management systems (citations follow main text).",
        s3_headers,
        s3_data,
        col_widths=[26, 24, 24, 24, 24, 22, 28, 30, 38],
        footnote=s3_footnote,
        center_cols=set(),
        bold_cols={1, len(s3_headers)},
    )

    # Sheet 4: Workflow References
    ws4 = wb.create_sheet("Workflow_References")
    s4_headers = [
        "Pipeline",
        "Ref. Release",
        "Citation Type",
        "Full Reference / Software Citation",
        "Primary DOI",
        "Zenodo DOI",
        "Official URL",
    ]
    s4_data = [
        [
            r["pipeline"],
            r.get("ref_release", "-"),
            r["type"],
            r["full_ref"],
            r["primary_doi"],
            r["zenodo_doi"],
            r["url"],
        ]
        for r in ref_rows
    ]
    _style_sheet(
        ws4,
        "Workflow References. Complete bibliography for the nf-core framework and all 48 modularized base pipelines",
        "Includes core nf-core framework papers, reference release tags, peer-reviewed pipeline publications, preprints, and Zenodo software archive DOIs.",
        s4_headers,
        s4_data,
        col_widths=[26, 13, 24, 72, 30, 26, 36],
        footnote="Footnote: For pipelines without a dedicated peer-reviewed publication, nf-core recommends citing the core framework papers (Ewels et al., 2020; Langer et al., 2025) together with the pipeline Zenodo archive DOI.",
        center_cols={2},
        bold_cols={1},
    )

    wb.save(ROOT / "Supplementary_Tables.xlsx")


def main() -> None:
    wf_rows = collect_workflow_rows()
    node_rows = collect_node_rows(wf_rows)
    ref_rows = collect_workflow_ref_rows()
    write_markdown_tables(wf_rows, node_rows, ref_rows)
    write_excel_workbook(wf_rows, node_rows, ref_rows)
    print(f"Generated Supplementary Tables S1 ({len(wf_rows)} workflows), S2 ({len(node_rows)} nodes), S3, and Workflow_References ({len(ref_rows)} entries).")


if __name__ == "__main__":
    main()
