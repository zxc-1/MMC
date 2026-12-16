// Curves come from verified attempts. No filesystem search or wavelength rounding.
function MMCRunReport(data) {
  const records = data.scans;
  const files = records.map(item => ({
    ...MMCFormat.fileInfo(item.name), name:item.name, key:item.name, curve:item.points,
    attempt:item.attempt, sha256:item.sha256,
  }));
  const logs = [{key:data.logName, name:data.logName, text:data.log}];
  const bands = data.bands;
  const bySection = new Map();
  records.forEach((item, index) => {
    const source = files[index];
    const {band, pol, role, angle, repeat, line, raw} = item;
    const id = JSON.stringify([data.run, angle, repeat]);
    if (!bySection.has(id)) {
      bySection.set(id, {
        id, angle, repeat, sourceKey:data.logName, sourceName:data.logName, line:line-1,
        date:data.date, machine:data.machine, size:data.size, sampleName:data.sample,
        sample:data.sample + '_' + data.size, standardName:true,
        records:[], issues:[], points:[], trace:data.trace, complete:false,
        groups:bands.flatMap((range,b) => ['S','P'].map(p => ({
          range, band:b, pol:p, issues:[], ready:false, slots:{Z:[],F:[],B:[]}, sources:{},
        }))),
      });
    }
    const section = bySection.get(id);
    const group = section.groups[band*2+(pol === 'P'?1:0)];
    const record = {
      key:String(index+1), scan:index+1, sourceKey:data.logName, line, raw,
      date:data.date, band, pol, role, sourceName:data.logName,
    };
    group.sources[role]=source;
    group.slots[role].push(record);
    section.records.push(record);
  });
  const sections = [...bySection.values()].sort((a,b)=>a.angle-b.angle || a.repeat-b.repeat);
  const parsed = {sections, bands, issues:[]};
  const report = MMCEngine.calculate({
    sections, bands, issues:[], detectors:[0], boundFiles:files, incidentChoices:{},
  }, {tolerance:data.tolerance});
  return {parsed, report, files, logs, bands, demo:data.simulated, folder:data.run};
}
