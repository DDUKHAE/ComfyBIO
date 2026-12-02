import importlib.util
import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

DESEQ2_MODULE = Path("nodes/deseq2.py").resolve()


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_deseq2_module_loads_standalone_and_owns_mappings():
    mod = load_module(DESEQ2_MODULE, "standalone_deseq2")
    assert "DESeq2" in mod.NODE_CLASS_MAPPINGS
    assert "DESeq2" in mod.NODE_DISPLAY_NAME_MAPPINGS

    cls = mod.NODE_CLASS_MAPPINGS["DESeq2"]
    assert hasattr(cls, "INPUT_TYPES")
    assert hasattr(cls, "RETURN_TYPES")
    assert cls.CATEGORY == "ComfyBIO/RNA-Seq"
    assert cls.FUNCTION == "run"

    inputs = cls.INPUT_TYPES()
    assert "count_matrix_csv" in inputs["required"]
    assert "sample_metadata_csv" in inputs["required"]
    assert "extra_command" in inputs["optional"]

    # Backward compatibility aliases
    assert mod.DESeq2Node is cls
    assert mod.DESeq2Analysis is cls
    assert mod.DESeq2AnalysisNode is cls


def _nb_background(n_samples, rng, mean=200, dispersion=0.1):
    """Replicate noise DESeq2 can fit; identical rows have zero dispersion and make DESeq2 stop."""
    size = 1 / dispersion
    return rng.negative_binomial(size, size / (size + mean), n_samples).tolist()


def test_deseq2_differential_expression_synthetic_dataset(tmp_path):
    mod = load_module(DESEQ2_MODULE, "standalone_deseq2")
    node = mod.DESeq2()

    # Generate synthetic count matrix: 3 control samples, 3 treated samples
    samples = ["ctrl_1", "ctrl_2", "ctrl_3", "trt_1", "trt_2", "trt_3"]
    genes = [f"Gene_{i:02d}" for i in range(1, 21)]

    # Gene_01: strongly upregulated in trt
    # Gene_02: strongly downregulated in trt
    # Gene_03..20: house-keeping / invariant background
    rng = np.random.default_rng(0)
    data = []
    for g in genes:
        if g == "Gene_01":
            row = [g, 15, 18, 16, 520, 560, 540]
        elif g == "Gene_02":
            row = [g, 620, 590, 610, 12, 15, 14]
        else:
            row = [g, *_nb_background(6, rng)]
        data.append(row)

    count_df = pd.DataFrame(data, columns=["gene_id"] + samples)
    counts_file = tmp_path / "raw_counts.csv"
    count_df.to_csv(counts_file, index=False)

    meta_df = pd.DataFrame({
        "sample_id": samples,
        "condition": ["control", "control", "control", "treated", "treated", "treated"],
    })
    meta_file = tmp_path / "sample_metadata.csv"
    meta_df.to_csv(meta_file, index=False)

    out_dir = tmp_path / "deseq2_out"
    res_csv, norm_csv, summary_json, _ = node.run(
        count_matrix_csv=str(counts_file),
        sample_metadata_csv=str(meta_file),
        output_dir=str(out_dir),
        condition_col="condition",
        contrast_reference="control",
        contrast_target="treated",
        alpha=0.05,
        lfc_threshold=1.0,
    )

    assert Path(res_csv).is_file()
    assert Path(norm_csv).is_file()

    # Check results columns
    res_df = pd.read_csv(res_csv)
    for col in ["gene_id", "baseMean", "log2FoldChange", "pvalue", "padj"]:
        assert col in res_df.columns

    # Verify strong upregulation for Gene_01 and downregulation for Gene_02
    gene_1_res = res_df[res_df["gene_id"] == "Gene_01"].iloc[0]
    gene_2_res = res_df[res_df["gene_id"] == "Gene_02"].iloc[0]

    assert gene_1_res["log2FoldChange"] > 3.0
    assert gene_1_res["padj"] < 0.05

    assert gene_2_res["log2FoldChange"] < -3.0
    assert gene_2_res["padj"] < 0.05

    summary = json.loads(Path(summary_json).read_text())
    assert summary["total_genes_tested"] == 20
    assert summary["significant_upregulated"] >= 1
    assert summary["significant_downregulated"] >= 1
    assert summary["total_significant_degs"] >= 2



def test_deseq2_rejects_missing_file():
    mod = load_module(DESEQ2_MODULE, "standalone_deseq2")
    with pytest.raises(FileNotFoundError, match="count_matrix_csv: empty or missing path"):
        mod.DESeq2().run(count_matrix_csv="nonexistent_counts.csv", sample_metadata_csv="nonexistent_meta.csv")

# Official pasilla fixtures, also used by the DESeq2 vignette. The metadata's fb
# suffix is removed exactly as shown in the upstream count-matrix example.
import csv
import gzip
import os
import time
import urllib.request

from tests.official_data import fetch_official_data
from nodes.common import run_tool
from nodes.deseq2 import DESeq2, _find_rscript


_NATIVE = r'''
suppressPackageStartupMessages(library(DESeq2))
a <- commandArgs(TRUE)
cts <- as.matrix(read.delim(a[1], row.names=1, check.names=FALSE))
meta <- read.csv(a[2], row.names=1, check.names=FALSE)
meta <- meta[colnames(cts),,drop=FALSE]
meta$condition <- relevel(factor(meta$condition),ref="untreated")
dds <- DESeqDataSetFromMatrix(cts,meta,~condition)
dds <- DESeq(dds,fitType="parametric",sfType="ratio",parallel=FALSE)
r <- as.data.frame(results(dds,contrast=c("condition","treated","untreated"),alpha=0.1,lfcThreshold=0,parallel=FALSE))
write.csv(data.frame(gene_id=rownames(r),r,check.names=FALSE),file.path(a[3],"deseq2_results.csv"),row.names=FALSE)
write.csv(data.frame(gene_id=rownames(dds),counts(dds,normalized=TRUE),check.names=FALSE),file.path(a[3],"normalized_counts.csv"),row.names=FALSE)
write.table(data.frame(colnames(dds),1/sizeFactors(dds)),file.path(a[3],"coverage_scale_factors.tsv"),sep="\t",quote=FALSE,row.names=FALSE,col.names=FALSE)
'''


@pytest.fixture(scope='module')
def official_pasilla(tmp_path_factory):
    if not _find_rscript():
        pytest.skip('bioconductor-deseq2 / Rscript not installed')
    root = Path(os.environ.get('DESEQ2_VALIDATION_DIR', tmp_path_factory.mktemp('pasilla'))).resolve()
    root.mkdir(parents=True, exist_ok=True)
    source = fetch_official_data('deseq2_pasilla_gene_counts.tsv.gz', root / 'data')
    annotation = fetch_official_data('deseq2_pasilla_sample_annotation.csv', root / 'data')
    counts = root / 'pasilla.counts.tsv'
    with gzip.open(source, 'rt') as f:
        counts.write_text(f.read())
    meta = root / 'metadata.csv'
    with annotation.open() as f, meta.open('w') as o:
        rows = csv.DictReader(f)
        writer = csv.writer(o)
        writer.writerow(['sample_id','condition'])
        writer.writerows((r['file'].removesuffix('fb'),r['condition']) for r in rows)
    return root, counts, meta


def _numeric_table(path):
    return pd.read_csv(path, sep='\t' if path.suffix=='.tsv' else ',', index_col=0,
                       header=None if path.name=='coverage_scale_factors.tsv' else 0)


def _compare_tables(reference, candidate, tolerance):
    assert reference.index.equals(candidate.index)
    assert reference.columns.equals(candidate.columns)
    a,b = reference.to_numpy(float),candidate.to_numpy(float)
    assert np.array_equal(np.isnan(a),np.isnan(b))
    delta = np.nan_to_num(np.abs(a-b),nan=0)
    assert np.all(delta <= tolerance)
    return delta


def test_official_three_native_runs_and_node(official_pasilla):
    root, counts, meta = official_pasilla
    script = root / 'independent_native.R'
    script.write_text(_NATIVE)
    tables = ('deseq2_results.csv','normalized_counts.csv','coverage_scale_factors.tsv')
    native = []
    commands = []
    for i in range(3):
        out = root / f'native_{i}'
        out.mkdir(exist_ok=True)
        argv = [_find_rscript(),'--vanilla',str(script),str(counts),str(meta),str(out)]
        commands.append(argv)
        proc = run_tool(argv,capture_output=True,text=True)
        (out/'stderr.txt').write_text(proc.stderr)
        assert proc.returncode==0,proc.stderr
        native.append({n:_numeric_table(out/n) for n in tables})
    paths = DESeq2().run(str(counts),str(meta),str(root/'node'),contrast_reference='untreated',contrast_target='treated')
    report = {}
    for name, idx in zip(tables,(0,1,3)):
        first = native[0][name]
        arrays = [np.nan_to_num(t[name].to_numpy(float), nan=0) for t in native]
        tolerance = np.nan_to_num(np.nanmax(np.stack(arrays),axis=0)-np.nanmin(np.stack(arrays),axis=0),nan=0)
        delta = _compare_tables(first,_numeric_table(Path(paths[idx])),tolerance)
        report[name] = {'max_native_difference':float(tolerance.max()),'max_node_difference':float(delta.max())}
    report['excluded_lines'] = []
    report['native_commands'] = commands
    (root/'concordance.json').write_text(json.dumps(report,indent=2))
    summary = json.loads(Path(paths[2]).read_text())
    assert summary['samples']==list(native[0]['normalized_counts.csv'].columns)
    assert summary['total_genes_tested']==len(native[0]['deseq2_results.csv'])


def _api(endpoint, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(os.environ['COMFYBIO_TEST_API']+endpoint,data=data,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=60) as response:
        return json.load(response)


def _prompt(graph, root, name):
    response = _api('/prompt',{'prompt':graph})
    (root/f'{name}_submission.json').write_text(json.dumps(response,indent=2))
    assert not response.get('node_errors'),response
    deadline = time.monotonic()+240
    while time.monotonic()<deadline:
        history = _api('/history/'+response['prompt_id'])
        if response['prompt_id'] in history:
            result = history[response['prompt_id']]
            (root/f'{name}_history.json').write_text(json.dumps(result,indent=2))
            assert result['status']['status_str']=='success',result
            return result
        time.sleep(0.5)
    pytest.fail('ComfyUI prompt did not finish within 240 seconds')


@pytest.mark.skipif(not os.environ.get('COMFYBIO_TEST_API'),reason='Set COMFYBIO_TEST_API to a running ComfyUI API')
@pytest.mark.parametrize('counts_from_abundance', ['lengthScaledTPM', 'no'])
@pytest.mark.parametrize('use_tximport', [True, False])
def test_official_comfyui_single_and_chain(official_pasilla, counts_from_abundance, use_tximport):
    root,counts,meta=official_pasilla
    single = root/'api_single'
    inputs = {'count_matrix_csv':str(counts),'sample_metadata_csv':str(meta),'contrast_reference':'untreated','contrast_target':'treated','output_dir':str(single)}
    _prompt({'1':{'class_type':'DESeq2','inputs':inputs}},root,'single')
    for name in ('deseq2_results.csv','normalized_counts.csv','coverage_scale_factors.tsv'):
        # Same native args and same numeric tolerance (all native runs deterministic).
        for i in range(3):
            _compare_tables(_numeric_table(root/f'native_{i}'/name),_numeric_table(single/name),0)
    assert (single/'summary.json').is_file()
    # Re-express official gene counts as gene-level Salmon-format estimates;
    # one transcript per gene, fixed effective lengths. No synthetic counts.
    count_df = pd.read_csv(counts,sep='\t',index_col=0)
    ids = list(reversed(count_df.columns))  # verify incoming order survives metadata alignment
    quant_files = []
    mapping = root/'tx2gene.tsv'
    mapping.write_text(''.join(f'{g}\t{g}\n' for g in count_df.index))
    for sid in ids:
        p=root/'quant'/sid/'quant.sf'
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('w') as f:
            writer=csv.writer(f,delimiter='\t');writer.writerow(['Name','Length','EffectiveLength','TPM','NumReads'])
            writer.writerows((g,1000,1000,1e6*v/count_df[sid].sum(),v) for g,v in count_df[sid].items())
        quant_files.append(str(p))
    txout=root/f'api_tximport_{counts_from_abundance}_{use_tximport}'; deout=root/f'api_chain_{counts_from_abundance}_{use_tximport}'
    chain={'1':{'class_type':'Tximport','inputs':{'quant_files':','.join(quant_files),'tx2gene_tsv':str(mapping),'counts_from_abundance':counts_from_abundance,'output_dir':str(txout)}},
           '2':{'class_type':'DESeq2','inputs':dict(inputs,count_matrix_csv=['1',0],output_dir=str(deout),use_tximport=use_tximport)},
           '3':{'class_type':'PreviewAny','inputs':{'source':['2',2]}}}
    result=_prompt(chain,root,f'chain_{counts_from_abundance}_{use_tximport}')
    assert '3' in result['outputs']
    assert (txout/'gene_counts.tsv').is_file()
    assert list(pd.read_csv(txout/'gene_counts.tsv',sep='\t').columns[1:])==ids
    assert json.loads((txout/'summary.json').read_text())['samples']==ids
    assert json.loads((deout/'summary.json').read_text())['samples']==ids
    assert list(pd.read_csv(deout/'normalized_counts.csv').columns[1:])==ids
    assert (deout/'deseq2_results.csv').is_file()
    assert [r[0] for r in csv.reader((deout/'coverage_scale_factors.tsv').open(),delimiter='\t')]==ids


def test_official_matrix_list_and_metadata_directory(official_pasilla):
    root, counts, meta = official_pasilla
    frame = pd.read_csv(counts, sep='\t', index_col=0)
    matrices = root/'matrix_batch'
    matrices.mkdir(exist_ok=True)
    first, second = matrices/'first.csv', matrices/'second.tsv.gz'
    frame.iloc[:, :3].to_csv(first)
    frame.iloc[:, 3:].to_csv(second, sep='\t', compression='gzip')
    metadata_dir = root/'metadata_directory'
    metadata_dir.mkdir(exist_ok=True)
    (metadata_dir/'samples.csv').write_text(meta.read_text())
    result = DESeq2().run(f'{second},{first}', str(metadata_dir), str(root/'batch_node'),
                         contrast_reference='untreated', contrast_target='treated',
                         extra_command='results=list(independentFiltering=FALSE)')
    expected = list(frame.columns[3:])+list(frame.columns[:3])
    assert list(pd.read_csv(result[1]).columns[1:]) == expected
    assert json.loads(Path(result[2]).read_text())['samples'] == expected
    assert all(Path(p).is_file() for p in result)


@pytest.fixture
def rsem_counts(tmp_path):
    from nodes.tximport import Tximport

    samples = ['ctrl_1', 'ctrl_2', 'ctrl_3', 'trt_1', 'trt_2', 'trt_3']
    rng = np.random.default_rng(42)
    counts = rng.negative_binomial(10, 0.05, (120, 6)) + 0.25
    files = []
    for j, sample in enumerate(samples):
        p = tmp_path / f'{sample}.genes.results'
        with p.open('w') as f:
            writer = csv.writer(f, delimiter='\t')
            writer.writerow(['gene_id', 'transcript_id(s)', 'length', 'effective_length', 'expected_count', 'TPM', 'FPKM'])
            for i, row in enumerate(counts):
                length = 500 + (i % 7) * 100 + (j % 3) * (i % 5) * 50
                writer.writerow([f'Gene_{i:03d}', f'Tx_{i:03d}', length + 100, length, row[j], row[j], row[j]])
        files.append(str(p))
    paths = Tximport().run(','.join(files), output_dir=str(tmp_path / 'tximport'),
                          quant_type='rsem', counts_from_abundance='no')
    meta = tmp_path / 'metadata.csv'
    pd.DataFrame({'sample_id': samples, 'condition': ['untreated'] * 3 + ['treated'] * 3}).to_csv(meta, index=False)
    return Path(paths[0]), meta


def test_tximport_counts_only_matches_native_matrix(rsem_counts, tmp_path):
    counts, meta = rsem_counts
    native = tmp_path / 'native'
    native.mkdir()
    script = tmp_path / 'native.R'
    script.write_text(_NATIVE.replace('DESeqDataSetFromMatrix(cts,meta', 'DESeqDataSetFromMatrix(round(cts),meta'))
    proc = run_tool([_find_rscript(), '--vanilla', str(script), str(counts), str(meta), str(native)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    paths = DESeq2().run(str(counts), str(meta), str(tmp_path / 'matrix'),
                        contrast_reference='untreated', contrast_target='treated', use_tximport=False)
    for name, idx in zip(('deseq2_results.csv', 'normalized_counts.csv', 'coverage_scale_factors.tsv'), (0, 1, 3)):
        _compare_tables(_numeric_table(native / name), _numeric_table(Path(paths[idx])), 0)
    # Omitted option preserves length correction, which matters for variable lengths.
    corrected = DESeq2().run(str(counts), str(meta), str(tmp_path / 'corrected'),
                            contrast_reference='untreated', contrast_target='treated')
    assert not np.allclose(pd.read_csv(paths[1]).iloc[:, 1:], pd.read_csv(corrected[1]).iloc[:, 1:])
    assert json.loads(Path(paths[2]).read_text())['use_tximport'] is False
    # Counts-only mode must not read even an unusable adjacent RDS.
    counts.with_name('tximport.rds').write_text('unreadable RDS')
    bypass = DESeq2().run(str(counts), str(meta), str(tmp_path / 'bypass'),
                         contrast_reference='untreated', contrast_target='treated', use_tximport=False)
    _compare_tables(_numeric_table(Path(paths[0])), _numeric_table(Path(bypass[0])), 0)


@pytest.mark.parametrize('bad_length', ['0', '-1', 'NA_real_', 'Inf'])
def test_tximport_invalid_length_actionable_error(rsem_counts, tmp_path, bad_length):
    counts, meta = rsem_counts
    rds = counts.with_name('tximport.rds')
    proc = run_tool([_find_rscript(), '--vanilla', '-e',
                     f'p <- commandArgs(TRUE)[1]; x <- readRDS(p); x$length[1,1] <- {bad_length}; saveRDS(x,p)', str(rds)],
                    capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    with pytest.raises(RuntimeError, match='finite positive lengths: 1 genes affected; examples .*Gene_000/ctrl_1.*use_tximport=False'):
        DESeq2().run(str(counts), str(meta), str(tmp_path / 'invalid'),
                     contrast_reference='untreated', contrast_target='treated')
    result = DESeq2().run(str(counts), str(meta), str(tmp_path / 'counts_only'),
                         contrast_reference='untreated', contrast_target='treated', use_tximport=False)
    assert all(Path(p).is_file() for p in result)
    assert len(pd.read_csv(result[0])) == 120


def test_rnaseq_workflow_uses_count_matrix_mode():
    from nodes.differential_expression import DESeq2
    from nodes.quantification import Tximport

    graph = json.loads(Path('workflows/nfcore_rnaseq.json').read_text(encoding='utf-8'))
    nodes = {n['type']: n for n in graph['nodes']}
    tx_names = [*Tximport.INPUT_TYPES()['required'], *Tximport.INPUT_TYPES()['optional']]
    de_names = [*DESeq2.INPUT_TYPES()['required'], *DESeq2.INPUT_TYPES()['optional']]
    tx_vals = dict(zip(tx_names, nodes['Tximport']['widgets_values']))
    de_vals = dict(zip(de_names, nodes['DESeq2']['widgets_values']))
    assert tx_vals['counts_from_abundance'] == 'lengthScaledTPM'
    assert de_vals['use_tximport'] is False
    assert de_names[-1] == 'extra_command'


@pytest.mark.skipif(not os.environ.get('COMFYBIO_TEST_API'), reason='Set COMFYBIO_TEST_API to a running ComfyUI API')
def test_comfyui_rsem_zero_length_counts_only(rsem_counts, tmp_path):
    counts, meta = rsem_counts
    quant_files = sorted(tmp_path.glob('*.genes.results'))
    for path in quant_files:
        frame = pd.read_csv(path, sep='\t')
        frame.loc[0, ['effective_length', 'expected_count', 'TPM', 'FPKM']] = 0
        frame.to_csv(path, sep='\t', index=False)
    graph = {
        '6': {
            'class_type': 'Tximport',
            'inputs': {
                'quant_files': ','.join(map(str, quant_files)),
                'counts_from_abundance': 'no',
                'quant_type': 'rsem',
                'output_dir': str(tmp_path / 'api_tximport'),
            },
        },
        '7': {
            'class_type': 'DESeq2',
            'inputs': {
                'count_matrix_csv': ['6', 0],
                'sample_metadata_csv': str(meta),
                'condition_col': 'condition',
                'contrast_reference': 'untreated',
                'contrast_target': 'treated',
                'use_tximport': False,
                'output_dir': str(tmp_path / 'api_deseq2'),
            },
        },
    }
    _prompt(graph, tmp_path, 'rsem_fixture')
    lengths = pd.read_csv(tmp_path / 'api_tximport/gene_length.tsv', sep='\t', index_col=0)
    assert (lengths.iloc[0] == 0).all()
    result = pd.read_csv(tmp_path / 'api_deseq2/deseq2_results.csv')
    assert len(result) == 120
    assert result.iloc[0]['baseMean'] == 0
    assert pd.isna(result.iloc[0]['padj'])
    assert json.loads((tmp_path / 'api_deseq2/summary.json').read_text())['use_tximport'] is False


def test_ratio_without_sf_type_matches_native(tmp_path):
    # Runs unchanged on DESeq2 1.12.4 and current DESeq2. Native ratio is the default.
    rng = np.random.default_rng(37)
    samples = ['c1', 'c2', 'c3', 't1', 't2', 't3']
    frame = pd.DataFrame(rng.negative_binomial(10, 0.05, (120, 6)),
                         index=[f'g{i}' for i in range(120)], columns=samples)
    counts = tmp_path / 'counts.tsv'
    frame.to_csv(counts, sep='\t')
    meta = tmp_path / 'metadata.csv'
    pd.DataFrame({'sample': samples, 'condition': ['untreated']*3 + ['treated']*3}).to_csv(meta, index=False)
    native = tmp_path / 'native'
    native.mkdir()
    script = tmp_path / 'native.R'
    script.write_text(_NATIVE.replace(',sfType="ratio"', ''))
    proc = run_tool([_find_rscript(), '--vanilla', str(script), str(counts), str(meta), str(native)],
                    capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    paths = DESeq2().run(str(counts), str(meta), str(tmp_path / 'node'),
                        contrast_reference='untreated', contrast_target='treated', use_tximport=False)
    for name, idx in zip(('deseq2_results.csv', 'normalized_counts.csv', 'coverage_scale_factors.tsv'), (0, 1, 3)):
        _compare_tables(_numeric_table(native / name), _numeric_table(Path(paths[idx])), 0)
