// SPDX-License-Identifier: GPL-3.0-or-later
// SPIR-V rewrites after the translation, for Adreno's compiler: SpvUnscaled.cs, SpvVertexUbo.cs, SpvFetchSink.cs and SpvFragmentUbo.cs, taken from Recompia (GPL-3.0-or-later; third_party/recompia).
// The picture stays the same: a module computes the same values from the same bindings, so its reflection stays valid.
// Usage: dmsh_spv < modules > rewritten     each module: u32 words, u32 stage (0 vertex, 1 fragment, others pass), the words; the answer has the same form in the same order, with
//        0 words for a module that stays as it is. One pass that fails on a module leaves that module as it is and says so on stderr.
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Collections.Generic;

static class DmshSpv
{
    static uint[] Rewrite(uint stage, uint[] w)
    {
        if (stage > 1) return null;
        uint[] r = SpvUnscaled.Run(w); w = r ?? w;
        if (stage == 0) return SpvVertexUbo.Run(w) ?? r;
        r = SpvFetchSink.Run(w) ?? r; return SpvFragmentUbo.Run(r ?? w) ?? r;   // the uniform reads are grouped once the code has its final place
    }

    static int Main()
    {
        using var input = new BufferedStream(Console.OpenStandardInput(), 1 << 20); using var output = new BufferedStream(Console.OpenStandardOutput(), 1 << 20);
        var modules = new List<(uint Stage, uint[] Words)>(); var head = new uint[2];
        while (true)
        {
            int n = input.ReadAtLeast(MemoryMarshal.AsBytes(head.AsSpan()), 8, throwOnEndOfStream: false); if (n == 0) break; if (n != 8) throw new EndOfStreamException();
            var w = new uint[head[0]]; input.ReadExactly(MemoryMarshal.AsBytes(w.AsSpan())); modules.Add((head[1], w));
        }
        var results = new uint[modules.Count][];
        Parallel.For(0, modules.Count, i =>
        {
            try { results[i] = Rewrite(modules[i].Stage, modules[i].Words); }
            catch (Exception e) { lock (modules) Console.Error.WriteLine($"[RED] module {i}: {e.GetType().Name}: {e.Message}; it stays as translated"); }
        });
        for (int i = 0; i < results.Length; ++i)
        {
            head[0] = (uint)(results[i]?.Length ?? 0); head[1] = modules[i].Stage; output.Write(MemoryMarshal.AsBytes(head.AsSpan()));
            if (results[i] != null) output.Write(MemoryMarshal.AsBytes(results[i].AsSpan()));
        }
        return 0;
    }
}
