"""Reference export for comparing native results to the previous JS engine in tests only."""
import json
from html import escape
from pathlib import Path
from measurement.reporting import _payload, export_run as export_native

ASSETS = Path(__file__).with_name("report_assets")
LEGACY_HTML = ASSETS / "MMC-Reflectance.template"

def _standalone(data):
    """Patch the known local version only. Abort on incompatible template changes."""
    html = LEGACY_HTML.read_text(encoding="utf-8")
    adapter = (ASSETS/"run-report.js").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c")
    start = html.index("    state.parsed = MMCFormat.parseLogs(state.logs,")
    end = html.index("    state.incidentChoices=state.report.incidentChoices;", start)
    html = html[:start] + "    Object.assign(state, MMCRunReport(runData));\n" + html[end:]
    replacements = [
        ("</head>", """<style>
        #logDrop,#dataDrop,#chooseCsv,#logSources,#dataSources,#settings,#exampleBtn,
        #renameSample,#editLogBtn,#sourceEdit,#editCurve{display:none!important}
        .run-label{color:inherit;font-size:13px;line-height:1.6;overflow-wrap:anywhere}
        #sourceBody{overflow-wrap:anywhere;white-space:pre-line;line-height:1.8}
        </style></head>"""),
        ("<h2>VUV · MMC 数据</h2>",
         '<h2>测量归档</h2><div class="run-label">'+escape(data["trace"])+"<br>"+
         escape(data["operation"])+"</div>"),
        ("模拟示例</span>", "模拟数据</span>"),
        ("  setDemo();\n})();", """  const runData = JSON.parse($('run-data').textContent);
  document.title=runData.trace;
  $('sourceDone').onclick=()=>$('sourceDialog').close();
  analyze().catch(error=>{$('globalInfo').textContent='报告读取失败。'+error.message;});
})();"""),
        ("action.onclick = () => openSource(group, role);", """
        action.onclick = () => {
          $('sourceBody').textContent = [records[0].raw,source.name,'采用记录 '+source.attempt,
            'SHA-256  '+source.sha256].join('\\n');
          $('sourceDialog').showModal();
        };"""),
        ("const status=[options.demo?'模拟数据':'',", "const status=[section.trace,", 2),
        ("    let row=lastRow+1;", """    let row=lastRow+1;
    for (const group of section.groups) for (const role of ['Z','F','B']) {
      const source=group.sources[role];
      const note=[group.pol+' 态',group.range.join('–')+' nm',
        {Z:'入射光',F:'反射光',B:'背景光'}[role],'Scan '+group.slots[role][0].scan,
        source.name,'采用记录 '+source.attempt].join(' · ');
      row++;
      rows.push(rowXml(row,cell('A',row,note,4),28));
      merges.push('A'+row+':'+endColumn+row);
    }"""),
        ("<script>", '<script type="application/json" id="run-data">'+payload+
         '</script>\n<script id="run-adapter">'+adapter+'</script>\n<script>'),
    ]
    for old, replacement, *expected in replacements:
        if html.count(old) != (expected[0] if expected else 1):
            raise ValueError("报告模板不兼容，请核对 MMC-Reflectance 版本。"+old[:28])
        html = html.replace(old, replacement)
    return html


def reference_report(folder,run,series):
    html = _standalone(_payload(run,series))
    path = export_native(folder,run,series).with_suffix(".html")
    path.write_text(html,encoding="utf-8")
    return path
