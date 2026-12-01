"""Run with: python tests/check_workflow_input_formats.py (no external tools needed)."""

import ast
import importlib
import inspect
import json
import re
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'engine' / 'src')]
from nodes.common import check_input_format
from nodes.registry import NODE_CLASS_MAPPINGS


def formats(cls, input_format='bam'):
    module = importlib.import_module(cls.__module__)
    tree = ast.parse(textwrap.dedent(inspect.getsource(cls.run)))
    return {call.args[1].value: eval(compile(ast.Expression(call.args[2]), '<extensions>', 'eval'),
                                   vars(module), {'input_format': input_format})
            for call in ast.walk(tree) if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name) and call.func.id == 'check_input_format'}


# Names read from the producing nodes' output paths (not RETURN_NAMES labels).
# Each tuple is producer module, output-name template, receiving class, receiving port.
UPSTREAM = [
    ('fastp', '{sid}.filtered.R1.fastq.gz', 'STARAlignReads', 'reads_fwd'),
    ('cutadapt', '{sid}.trimmed.R1.fastq.gz', 'STARAlignReads', 'reads_fwd'),
    ('trimmomatic', '{sid}.trimmed.R2.fastq.gz', 'HISAT2Align', 'reads_rev'),
    ('trim_galore', '.fq.gz', 'Bowtie2Align', 'reads_fwd'),
    ('star', 'Aligned.sortedByCoord.out.bam', 'SamtoolsSort', 'input_bam'),
    ('star', 'Aligned.toTranscriptome.out.bam', 'RSEMCalculateExpression', 'transcriptome_bam'),
    ('star', '{sid}.unmapped.R1.fastq', 'SalmonQuantReads', 'reads_fwd'),
    ('star', 'chrNameLength.txt', 'BedGraphToBigWig', 'chrom_sizes'),
    ('bowtie2', '{sid}.aligned.sam', 'SamtoolsView', 'input_bam'),
    ('hisat2', '{sid}.aligned.sam', 'SamtoolsView', 'input_bam'),
    ('bwa_mem2', '{sid}.aligned.sam', 'SamtoolsView', 'input_bam'),
    ('samtools', '.bam', 'StringTie', 'input_bam'),
    ('salmon', 'quant.sf', 'Tximport', 'quant_files'),
    ('kallisto', 'abundance.tsv', 'Tximport', 'quant_files'),
    ('kallisto', 'abundance.h5', 'Tximport', 'quant_files'),
    ('rsem', '.genes.results', 'Tximport', 'quant_files'),
    ('rsem', '.isoforms.results', 'Tximport', 'quant_files'),
    ('stringtie', 't_data.ctab', 'Tximport', 'quant_files'),
    ('stringtie', '{sid}.transcripts.gtf', 'STARGenomeGenerate', 'gtf_file'),
    ('tximport', 'gene_counts.tsv', 'DESeq2', 'count_matrix_csv'),
    ('deseq2', 'normalized_counts.csv', 'DESeq2', 'count_matrix_csv'),
    ('deseq2', 'coverage_scale_factors.tsv', 'BedtoolsGenomeCoverage', 'scale_factors'),
    ('bedtools', '{sid}.{label}.bedgraph', 'BedGraphToBigWig', 'bedgraph_file'),
]


def main():
    catalog = set(re.findall(r'^\| `([^`]+)`', (ROOT / 'supplementary_table_s1_node_catalog.md').read_text(), re.M))
    checked = {name: formats(NODE_CLASS_MAPPINGS[name]) for name in catalog}
    assert len(checked) == 24 and all(checked.values())
    workflow_count = literal_count = 0
    with tempfile.TemporaryDirectory() as tmp:
        def check(value, cls, port, extensions):
            for raw in value.split(','):
                if raw.strip():
                    # Materialize names: missing repository data must not bypass validation.
                    path = Path(tmp) / Path(raw.strip()).name
                    path.touch()
                    check_input_format(str(path), f'{cls}.{port}', extensions)

        for file in sorted((ROOT / 'workflows').glob('*.json')):
            graph = json.loads(file.read_text())
            workflow_count += 1
            if 'nodes' in graph:
                nodes = []
                for node in graph['nodes']:
                    cls = node['type']
                    if cls not in checked:
                        continue
                    schema = NODE_CLASS_MAPPINGS[cls].INPUT_TYPES()
                    ports = list(schema.get('required', {})) + list(schema.get('optional', {}))
                    inputs = dict(zip(ports, node.get('widgets_values', [])))
                    linked = {p['name'] for p in node.get('inputs', []) if p.get('link') is not None}
                    nodes.append((cls, {p: v for p, v in inputs.items() if p not in linked}))
            else:
                nodes = [(n['class_type'], n['inputs']) for n in graph.values()]
            for cls, inputs in nodes:
                if cls not in checked:
                    continue
                for port, extensions in formats(NODE_CLASS_MAPPINGS[cls], inputs.get('input_format', 'bam')).items():
                    value = inputs.get(port)
                    if isinstance(value, str) and value.strip(' ,'):
                        check(value, cls, port, extensions)
                        literal_count += sum(bool(x.strip()) for x in value.split(','))
        for module, name, cls, port in UPSTREAM:
            mod_path = Path(importlib.import_module(f'nodes.{module}').__file__)
            assert name in mod_path.read_text(), (module, name)
            check(name, cls, port, checked[cls][port])
        # Both spellings are used for coverage tracks; metadata comes from workflow sample sheets.
        for name in ('sample.bedGraph', 'sample.bedgraph'):
            check(name, 'BedGraphToBigWig', 'bedgraph_file', checked['BedGraphToBigWig']['bedgraph_file'])
    print(f'PASS: {len(checked)} analysis nodes have input-format checks')
    print(f'PASS: {workflow_count} workflow JSON files, {literal_count} literal file inputs')
    print(f'PASS: {len(UPSTREAM)} upstream output names and 2 bedGraph case variants')


if __name__ == '__main__':
    main()
