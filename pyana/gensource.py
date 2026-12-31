import os.path
import re
import json

from writer import get_sourcefile_map
from scolor import SyntaxColorer, colorize_file

def write_source(filename):
    sourcefile_map = get_sourcefile_map()
    print('...writing', len(sourcefile_map), 'source files:', filename)
    
    map = {}
    for srcfile in sourcefile_map:
        pathname = os.path.join('gamesrc', srcfile)
        lines = []
        with open(pathname) as infl:
            for ln in infl.readlines():
                lines.append(ln.rstrip())
        map[srcfile] = lines

    fl = open(filename, 'w')
    fl.write('window.gamedat_sourcefiles = ');
    json.dump(map, fl, separators=(',', ':'))
    fl.write(';\n')
    fl.close()

pat_spaces = re.compile('^[ ]+$')

def write_source_colored(filename, zcode, reindent=False):
    sourcefile_map = get_sourcefile_map()
    print('...writing colorized', len(sourcefile_map), 'source files:', filename)

    colorer = SyntaxColorer()
    colorer.prep(zcode)
    map = {}
    for srcfile in sourcefile_map:
        lines = colorize_file(colorer, os.path.join('gamesrc', srcfile), reindent=reindent)
        shortlines = []
        for srcline in lines:
            ls = []
            for (col, val) in srcline:
                if not col:
                    match = pat_spaces.match(val)
                    if match:
                        ls.append(match.endpos)
                    else:
                        ls.append(val)
                else:
                    ls.append([str(col).title(), val])
            shortlines.append(ls)
        map[srcfile] = shortlines

    fl = open(filename, 'w')
    fl.write('window.gamedat_sourcefiles = ');
    json.dump(map, fl, separators=(',', ':'))
    fl.write(';\n')
    fl.close()
    
