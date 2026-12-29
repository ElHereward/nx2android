#!/usr/bin/env python3
"""WarpVotes on real IR, run lane by lane before and after: votes on the bits of one word share a reduction, and nothing any lane reads changes. Requires .NET 10 (DOTNET)."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SHADER = ROOT / 'nxnative/dm/third_party/ryujinx/src/Ryujinx.Graphics.Shader'
CODE = r'''
using System;using System.Collections.Generic;using System.Linq;
using Ryujinx.Graphics.Shader.IntermediateRepresentation;using Ryujinx.Graphics.Shader.Translation.Optimizations;
using static Ryujinx.Graphics.Shader.IntermediateRepresentation.OperandHelper;
static class Test {
 static int N;static bool[] Active;static BasicBlock B;static Operand Lane;static Random R;
 static Operand Op(Instruction i,params Operand[] s){var d=Local();B.Operations.AddLast(new Operation(i,d,s));return d;}
 static Operand Vote(Operand pred){var d=Local();B.Operations.AddLast(new Operation(Instruction.BallotWarp,N,d,pred,Lane));return d;}
 static Operand Bit(Operand w,int bits,bool swap){return Op(Instruction.CompareNotEqual,swap?Op(Instruction.BitwiseAnd,Const(bits),w):Op(Instruction.BitwiseAnd,w,Const(bits)),Const(0));}
 static uint[] Map(Func<int,uint> f)=>Enumerable.Range(0,N).Select(f).ToArray();
 static Dictionary<Operand,uint[]> Run(Dictionary<Operand,uint[]> v) {
  v=new(v);
  foreach(var n in B.Operations) {
   var o=(Operation)n;var s=Enumerable.Range(0,o.SourcesCount).Select(k=>o.GetSource(k)).Select(x=>x.Type==OperandType.Constant?Map(_=>(uint)x.Value):v[x]).ToArray();
   uint Warp(int w,Func<int,uint> f){uint r=0;for(int j=0;j<32;j++)if(w*32+j<N&&Active[w*32+j])r|=f(w*32+j);return r;}
   uint Ballot(int w)=>Warp(w,k=>s[0][k]!=0?1u<<(k%32):0);
   v[o.Dest]=o.Inst switch {
    Instruction.BallotWarp=>Map(i=>Ballot(i/32)),Instruction.Ballot=>Map(_=>Ballot(o.Index)),Instruction.ReduceOrWarp=>Map(i=>Warp(i/32,k=>s[0][k])),
    Instruction.BitwiseAnd=>Map(i=>s[0][i]&s[1][i]),Instruction.BitwiseOr=>Map(i=>s[0][i]|s[1][i]),Instruction.ShiftRightU32=>Map(i=>s[0][i]>>(int)s[1][i]),
    Instruction.CompareEqual=>Map(i=>s[0][i]==s[1][i]?uint.MaxValue:0),Instruction.CompareNotEqual=>Map(i=>s[0][i]!=s[1][i]?uint.MaxValue:0),
    Instruction.ConditionalSelect=>Map(i=>s[0][i]!=0?s[1][i]:s[2][i]),_=>throw new Exception(o.Inst.ToString())};
  }
  return v;
 }
 static void Check(bool ok,string m){if(!ok)throw new Exception(m);}
 static int Count(Instruction i)=>B.Operations.Count(n=>((Operation)n).Inst==i);
 static void Main() {
  int cases=0;
  foreach(int width in new[]{64,128})for(int seed=0;seed<300;seed++) {
   N=width;R=new Random(seed);B=new BasicBlock();Lane=Local();var keep=new List<Operand>();
   var words=Enumerable.Range(0,3).Select(_=>Local()).ToArray();
   for(int w=0;w<3;w++) {
    Operand sum=null;int votes=R.Next(0,33);   // w's bits put together again as the compiler does it, with single-bit, many-bit and other-valued votes among them
    for(int b=0;b<votes;b++) {
     int bits=R.Next(8)==0?R.Next(1,1<<20):1<<b;var ballot=Vote(Bit(words[w],bits,R.Next(2)==0));
     bool none=R.Next(4)==0;var any=Op(none?Instruction.CompareEqual:Instruction.CompareNotEqual,ballot,Const(0));
     int value=R.Next(8)==0?R.Next():bits;var part=none?Op(Instruction.ConditionalSelect,any,Const(0),Const(value)):Op(Instruction.ConditionalSelect,any,Const(value),Const(0));
     sum=sum==null?part:Op(Instruction.BitwiseOr,sum,part);keep.Add(any);
    }
    if(sum!=null)keep.Add(sum);
   }
   if(R.Next(2)==0)keep.Add(Op(Instruction.BitwiseOr,Vote(Bit(words[0],4,false)),Const(0)));                                       // the mask itself is read
   var p=Bit(words[1],2,false);keep.Add(Op(Instruction.CompareEqual,Vote(p),Vote(Const(-1))));    // vote.all
   Active=Map(_=>(uint)R.Next(3)).Select(x=>x!=0).ToArray();
   var input=new Dictionary<Operand,uint[]>{[Lane]=Map(i=>(uint)i)};foreach(var w in words)input[w]=Map(_=>(uint)(R.NextInt64(1L<<32)&R.NextInt64(1L<<32)&R.NextInt64(1L<<32)&R.NextInt64(1L<<32)&R.NextInt64(1L<<32)));
   var before=Run(input);WarpVotes.RunPass(new[]{B});var after=Run(input);
   Check(Count(Instruction.BallotWarp)==0,"a ballot is left over");
   foreach(var k in keep)for(int i=0;i<N;i++)Check(before[k][i]==after[k][i],$"lane {i} of {N}, seed {seed}: {before[k][i]:x} became {after[k][i]:x}");
   cases++;
  }
  // the pattern itself: a word's OR out of 32 votes is one reduction and a mask, no ballot
  N=128;B=new BasicBlock();Lane=Local();var word=Local();Operand all=null;
  for(int b=0;b<32;b++){var part=Op(Instruction.ConditionalSelect,Op(Instruction.CompareNotEqual,Vote(Bit(word,1<<b,false)),Const(0)),Const(1<<b),Const(0));all=all==null?part:Op(Instruction.BitwiseOr,all,part);}
  WarpVotes.RunPass(new[]{B});
  Check(Count(Instruction.ReduceOrWarp)==1&&Count(Instruction.Ballot)==0,"32 votes on one word are not one reduction");
  Check(all.AsgOp is Operation{Inst:Instruction.BitwiseAnd} m&&((Operation)m.GetSource(0).AsgOp).Inst==Instruction.ReduceOrWarp&&m.GetSource(1).Value==-1,"the bits are not the reduction's word");
  Console.WriteLine($"PASS {cases} blocks of votes");
 }
}
'''


class WarpVotes(unittest.TestCase):
    def test_votes_keep_their_values(self):
        dotnet = os.environ.get('DOTNET') or shutil.which('dotnet')
        if not dotnet:
            self.skipTest('requires .NET 10; set DOTNET')
        parent = ROOT / 'target/tests'
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='warp-votes-', dir=parent) as folder:
            p = Path(folder)
            files = [f for f in (SHADER / 'IntermediateRepresentation').glob('*.cs') if f.name != 'TextureOperation.cs'] + [SHADER / 'Translation/Optimizations/WarpVotes.cs'] + [SHADER / 'Decoders' / n for n in ('Register.cs', 'RegisterConsts.cs', 'RegisterType.cs')]
            (p / 'test.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><EnableNETAnalyzers>false</EnableNETAnalyzers></PropertyGroup><ItemGroup>'
                + ''.join(f'<Compile Include="{f}"/>' for f in files) + '</ItemGroup></Project>', encoding='utf-8')
            (p / 'Program.cs').write_text(CODE, encoding='utf-8')
            run = subprocess.run([dotnet, 'run', '--project', str(p / 'test.csproj'), '-c', 'Release', '--verbosity', 'quiet'], capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn('PASS', run.stdout)


if __name__ == '__main__':
    unittest.main()
