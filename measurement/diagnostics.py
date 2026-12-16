"""Local, isolated acceptance check. No live station or window is constructed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from measurement.method import Library, require
from measurement.runner import Session
from measurement.reporting import results
from measurement.native_report import build_xlsx


def verify():
    with TemporaryDirectory(prefix="MMC-check-") as tmp:
        library=Library(tmp)
        draft=library.new()
        library.pick(draft,0)
        draft.update(sample='SELFTEST',size='2 inch',operator='MMC',source='sim')
        s=Session(library,library.start(draft))
        s.begin()
        for _ in range(18):
            if s.state == "confirm":
                s.confirm()
            s.tick(500)
        curves=s.series()
        data=results(s.run,curves)
        require(len(data)==223 and all(row[-1] is not None for row in data)
                and sum(map(len,curves))==1338, "模拟结果不完整")
        with ZipFile(build_xlsx(s.run,curves,Path(tmp)/'selftest.xlsx')) as workbook:
            require(workbook.testzip() is None, "工作簿校验失败")
        s.archive()
        require(s.state=='archived',"无法归档")
    return "模拟自检通过   ·   18 条扫描 / 1,338 点 / 223 行反射率\nExcel 与归档正常。自检未访问设备或正式记录。"


def self_test():
    print(verify())
    return 0
