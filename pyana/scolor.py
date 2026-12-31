from enum import StrEnum
import re

from zillex import Lexer, TokType, dumptokens
from zillex import posLE, posGT, UntabReader
from zilana import teststaticcond, ZRoutine
from monkey import monkeyadjustifdef
from writer import get_attributes, get_properties

class Color(StrEnum):
    STR = 'STR'           # String
    ID = 'ID'             # Normal identifier (will link to def)
    IMPLID = 'IMPLID'     # Identifier with no definition (will open a tab)
    LOCALID = 'LOCALID'   # Local-variable identifier
    IDDEF = 'IDDEF'       # Identifier being defined
    DICT = 'DICT'         # Dictionary word
    COMMENT = 'COMMENT'   # Commented-out element
    IFNDEF = 'IFNDEF'     # Compiled-out element
    DIFF = 'DIFF'         # Element marked as changed (for 3zork)

class SyntaxColorer:
    def __init__(self):
        self.gameid = None
        self.compileconstants = {}
        self.implicitids = set()
        self.linkids = {}
        self.loctoentity = {}

    def prep(self, zcode, usegamedat=True):
        self.gameid = zcode.gameid
        
        self.compileconstants.update(zcode.compileconstants)
    
        # A global can be defined more than once (see LUCKY, WON-FLAG).
        # We just let one definition win.
        self.absorb_entities([ (glo, glo.gtok) for glo in zcode.globals ], dupcheck=False)
        self.absorb_entities([ (obj, obj.objtok) for obj in zcode.objects ])
        self.absorb_entities([ (rtn, rtn.rtok) for rtn in zcode.routines ])
        self.absorb_entities([ (con, con.ctok) for con in zcode.constants ], dupcheck=False)

        if usegamedat:
            for (num, attr) in get_attributes():
                if attr in self.implicitids:
                    raise Exception('symbol clash: %s' % (attr,))
                self.implicitids.add(attr)
            for (num, prop) in get_properties():
                self.implicitids.add('P?'+prop)

    def absorb_entities(self, ls, dupcheck=True):
        for obj, tok in ls:
            if dupcheck and obj.name in self.linkids:
                raise Exception('symbol clash: %s' % (obj.name,))
            self.linkids[obj.name] = tok
            if tok:
                lockey = tok.posstr()
                if lockey in self.loctoentity:
                    raise Exception('location clash (%s): %s' % (obj, lockey,))
                self.loctoentity[lockey] = obj

    def colorize(self, tokls, res, defentity=None, depth=0):
        localids = set()
        if defentity and isinstance(defentity, ZRoutine):
            localids = set(defentity.args)
            
        for tok in tokls:
            if self.gameid is not None and monkeyadjustifdef(tok, self.gameid, forscolor=True):
                res.append( (tok, Color.IFNDEF) )
                continue
            if tok.typ is TokType.STR:
                if tok.val in ('AUX', 'OPTIONAL', 'ARGS'):
                    # not really a string
                    continue
                res.append( (tok, Color.STR) )
                continue
            if tok.typ is TokType.ID:
                if tok.val in localids:
                    res.append( (tok, Color.LOCALID) )
                elif tok.val in self.linkids:
                    if defentity and defentity.name == tok.val:
                        res.append( (tok, Color.IDDEF) )
                    else:
                        res.append( (tok, Color.ID) )
                elif tok.val in self.implicitids:
                    res.append( (tok, Color.IMPLID) )
                elif tok.val.startswith('W?'):
                    res.append( (tok, Color.DICT) )
                continue
            
            if tok.typ is TokType.GROUP and tok.val == ';':
                res.append( (tok, Color.COMMENT) )
                continue
            
            if tok.typ is TokType.GROUP and tok.val == '%' and tok.children:
                ctok = tok.children[0]
                if ctok.matchform('COND', 0):
                    self.colorize([ ctok.children[0] ], res, defentity, depth+1)
                    found = None
                    for cgrp in ctok.children[ 1 : ]:
                        if found:
                            res.append( (cgrp, Color.IFNDEF) )
                            continue
                        found = teststaticcond(cgrp, self.compileconstants)
                        if found:
                            self.colorize([ cgrp ], res, defentity, depth+1)
                        else:
                            res.append( (cgrp, Color.IFNDEF) )
                            continue
                    continue
            if depth == 0 and tok.matchform('COND', 0):
                self.colorize([ tok.children[0] ], res, defentity, depth+1)
                found = None
                for cgrp in tok.children[ 1 : ]:
                    if found:
                        res.append( (cgrp, Color.IFNDEF) )
                        continue
                    found = teststaticcond(cgrp, self.compileconstants)
                    if found:
                        self.colorize([ cgrp ], res, defentity, depth+1)
                    else:
                        res.append( (cgrp, Color.IFNDEF) )
                        continue
                continue
                
            if tok.typ is TokType.GROUP and tok.val == '()' and tok.children:
                if tok.children[0].idmatch(('SYNONYM', 'ADJECTIVE')):
                    for subtok in tok.children[1:]:
                        if subtok.typ is TokType.ID:
                            res.append( (subtok, Color.DICT) )
                        if subtok.typ is TokType.GROUP and subtok.val == ';':
                            res.append( (subtok, Color.COMMENT) )
                    continue
                if tok.children[0].idmatch('PSEUDO'):
                    for subtok in tok.children[1:]:
                        if subtok.typ is TokType.STR:
                            res.append( (subtok, Color.DICT) )
                        if subtok.typ is TokType.ID and subtok.val in self.linkids:
                            res.append( (subtok, Color.ID) )
                    continue
            if tok.matchform('BUZZ', 1):
                for subtok in tok.children[1:]:
                    if subtok.typ is TokType.ID:
                        res.append( (subtok, Color.DICT) )
                continue
            if tok.matchform('DIRECTIONS', 1):
                for subtok in tok.children[1:]:
                    if subtok.typ is TokType.ID:
                        res.append( (subtok, Color.DICT) )
                continue
            if tok.matchform('SYNONYM', 1):
                for subtok in tok.children[1:]:
                    if subtok.typ is TokType.ID:
                        res.append( (subtok, Color.DICT) )
                continue
            if tok.matchform('SYNTAX', 3):
                eqpos = 1
                for subtok in tok.children[1:]:
                    if subtok.idmatch('='):
                        break
                    if subtok.typ is TokType.ID and subtok.val != 'OBJECT':
                        res.append( (subtok, Color.DICT) )
                    eqpos += 1
                self.colorize(tok.children[ eqpos+1 : ], res, defentity, depth+1)
                continue
            
            if tok.children:
                subentity = defentity
                if not subentity:
                    lockey = tok.posstr()
                    if lockey in self.loctoentity:
                        subentity = self.loctoentity[lockey]
                self.colorize(tok.children, res, subentity, depth+1)


### special-case property names in a ROOM/OBJECT declaration
### (and special-special case the DIR TO/PER/etc lines)
        
def colorize_file(colorer, filename, reindent=False):
    # This is awkward. We just parsed the ZIL for the zcode object,
    # but we want to do it again for the syntax coloring. (The first
    # time we stripped out comments and conditional compilation, but
    # now we leave them in.)
    #
    # If the original parsing might have game-specific monkeypatches,
    # we probably now want to omit them. Unless we don't. So we use a
    # modified monkey string.
    
    lex = Lexer(filename, monkeypatch=colorer.gameid+'.scolor')
    tokls = lex.readfile(includes=False)
    #dumptokens(tokls, withpos=True)
    
    colres = []
    colorer.colorize(tokls, colres)
    #dumpcolors(colres)

    indentres = None
    if reindent:
        indentres = {}
        doreindent(tokls, indentres)
        #dumpindent(indentres)
    
    lines = color_file_lines(filename, colres, indentres)
    #dumplines(lines)
    return lines

def dumpcolors(ls):
    for (tok, color) in ls:
        print('%s: %s %s' % (color, tok.posstr(), tok, ))

INDENT = 2
MAXSTEP = 32

def doreindent(tokls, res, parent=None, depth=0):
    for tokindex, tok in enumerate(tokls):
        begfile, begline, begchar = tok.pos
        endfile, endline, endchar = tok.endpos

        if begline not in res:
            if depth == 0:
                newindent = 0
            else:
                parentline = parent.pos[1]
                parentorig, parentindent = res[parentline]
                
                sib = None
                if tokindex >= 1:
                    sib = tokls[0]
                    _, sibline, sibchar = sib.pos
                if sib and parent.typ is TokType.GROUP and sib.typ is TokType.ID and sibline == parentline:
                    if tokindex >= 2:
                        sib2 = tokls[1]
                        _, sib2line, sib2char = sib2.pos
                        if sib2.typ is TokType.ID and sib2line == parentline:
                            sib = None
                        else:
                            sib = sib2
                if sib:
                    _, sibline, sibchar = sib.pos
                    siblineorig, siblineindent = res[sibline]
                    if siblineorig is None:
                        newindent = INDENT
                    else:
                        newindent = (sibchar-1) + (siblineindent-siblineorig)
                        if newindent > parentindent + MAXSTEP:
                            newindent = parentindent + MAXSTEP
                else:
                    newindent = parentindent + INDENT
                
            res[begline] = (begchar-1, newindent)

        if tok.typ is TokType.STR:
            endval = endline if endchar == 0 else endline+1
            for val in range(begline, endval):
                if val not in res:
                    res[val] = (None, None)
            
        if tok.children:
            doreindent(tok.children, res, tok, depth+1)

def dumpindent(res):
    lines = list(res.keys())
    lines.sort()
    for linenum in lines:
        print(linenum, res[linenum])
            
def color_file_lines(filename, colorls, indentmap):
    pat_spaces = re.compile('^[ ]+')
    
    colorls = list(colorls)
    res = []
    
    with UntabReader(open(filename)) as infl:
        col = colorls and colorls.pop(0)
        
        linenum = 1
        for ln in infl.readlines():
            ln = ln.rstrip()
            
            curline = []
            charnum = 1
            endchar = 1+len(ln)

            if indentmap is not None:
                origindent = 0
                match = pat_spaces.match(ln)
                if match:
                    origindent = len(match.group(0))
                    charnum += origindent

                tmpindent, newindent = indentmap.get(linenum, (None, None))
                #if tmpindent is not None:
                #    assert tmpindent == origindent
                if newindent is None:
                    newindent = origindent
                if origindent == 0:
                    newindent = 0
                    
                if newindent:
                    curline.append( (None, ' '*newindent) )
                
            while charnum < endchar:
                lastcharnum = charnum
                while col and posLE(col[0].endpos, (linenum, charnum)):
                    col = colorls and colorls.pop(0)
                if not col:
                    charnum = endchar
                    if lastcharnum < charnum:
                        curline.append( (None, ln[lastcharnum-1 : charnum-1]) )
                    continue
                
                _, colline, colchar = col[0].pos
                if posGT((colline, colchar), (linenum, charnum)):
                    if colline > linenum:
                        charnum = endchar
                    else:
                        charnum = colchar
                    if lastcharnum < charnum:
                        curline.append( (None, ln[lastcharnum-1 : charnum-1]) )
                    continue
                
                _, colendline, colendchar = col[0].endpos
                if colendline > linenum:
                    charnum = endchar
                else:
                    charnum = colendchar
                if lastcharnum < charnum:
                    curline.append( (col[1], ln[lastcharnum-1 : charnum-1]) )
                    
            res.append(curline)
            linenum += 1

    return res

def dumplines(lines):
    for ln in lines:
        for color, val in ln:
            if color:
                print('[%s]' % (color.lower(),), end='')
            print(val, end='')
            if color:
                print('[/%s]' % (color.lower(),), end='')
        print()
        
