#!/usr/bin/env python3
"""Generate dm/android/vk32_gen.h, the 32-bit side of the Vulkan calls (vk32_android.c), from the Vulkan registry.

    python nxnative/dm/tools/gen_vk32.py <vk.xml of the Vulkan-Headers package>

A 32-bit game's Vulkan structures hold 4-byte pointers, size_t and dispatchable handles, so each one that has such a member (or nests one that has) gets a twin
with the 32-bit layout and a conversion into the driver's (in_*) and, for what the driver fills in, back (out_*). A structure without such a member is the same
in both and is passed as it is. Each command gets a function that reads its arguments as AAPCS32 passes them. The output is committed: the registry is not here.
Only what the vendored vulkan_core.h declares is written. Scope: the commands of Vulkan 1.0 to 1.3 and the extensions in EXTENSIONS; a name with a KHR or EXT
suffix that became core is found under its core name at run time.
"""
import pathlib, re, sys
import xml.etree.ElementTree as ET

DM = pathlib.Path(__file__).resolve().parents[1]
EXTENSIONS = ('VK_KHR_surface', 'VK_KHR_swapchain', 'VK_KHR_get_surface_capabilities2', 'VK_NN_vi_surface', 'VK_EXT_debug_report', 'VK_EXT_debug_utils', 'VK_EXT_debug_marker')
BY_HAND = {'vkGetInstanceProcAddr', 'vkGetDeviceProcAddr', 'vkMapMemory', 'vkUnmapMemory', 'vkFreeMemory', 'vkAllocateMemory'}   # vk32_android.c
# Members the specification lets a game leave as garbage: read only when the condition holds (s: the 32-bit structure)
READ_IF = {
    ('VkGraphicsPipelineCreateInfo', 'pTessellationState'): 'gp_tess(s)',
    ('VkGraphicsPipelineCreateInfo', 'pViewportState'): 'gp_raster(s)',
    ('VkGraphicsPipelineCreateInfo', 'pMultisampleState'): 'gp_raster(s)',
    ('VkGraphicsPipelineCreateInfo', 'pDepthStencilState'): 'gp_raster(s)',
    ('VkGraphicsPipelineCreateInfo', 'pColorBlendState'): 'gp_raster(s)',
}
W64 = {'uint64_t', 'int64_t', 'VkDeviceSize', 'VkDeviceAddress', 'VkFlags64', 'double'}


class Var:   # a structure member or a parameter
    def __init__(self, e):
        for c in list(e):
            if c.tag == 'comment':
                c.text = ''
        full = ''.join(((e.text or ''), *((''.join(c.itertext()) if c.tag != 'comment' else '') + (c.tail or '') for c in e)))
        self.type, self.name = e.find('type').text, e.find('name').text
        head, tail = full[:full.rindex(self.name)], full[full.rindex(self.name) + len(self.name):]
        self.stars, self.const = head.count('*'), 'const' in head.split('*')[0]
        self.dims = re.findall(r'\[([^\]]+)\]', tail)
        self.len = (e.get('len') or '').split(',')[0]
        self.stype = (e.get('values') or '') if self.name == 'sType' else ''


class Gen:
    def __init__(self, registry, header):
        r = ET.parse(registry).getroot()
        self.header = header
        self.cat, self.members, self.disp, self.alias, self.flags64, self.extends = {}, {}, set(), {}, set(), {}
        ok = lambda e: 'vulkan' in (e.get('api') or 'vulkan').split(',')
        for t in r.iter('type'):
            if not t.get('category') or not ok(t):
                continue
            n = t.get('name') or (t.find('name').text if t.find('name') is not None else None) or (t.find('proto/name').text if t.find('proto/name') is not None else None)
            if t.get('alias'):
                self.alias[n] = t.get('alias')
                continue
            self.cat[n] = t.get('category')
            if t.get('category') == 'handle' and t.find('type').text == 'VK_DEFINE_HANDLE':
                self.disp.add(n)
            if t.get('category') == 'bitmask' and t.find('type') is not None and t.find('type').text == 'VkFlags64':
                self.flags64.add(n)
            if t.get('category') in ('struct', 'union'):
                self.members[n] = [Var(m) for m in t.findall('member') if ok(m)]
                self.extends[n] = (t.get('structextends') or '').split(',') if t.get('structextends') else []
        self.cmds = {}
        for c in r.iter('command'):
            if c.find('proto') is not None and ok(c):
                self.cmds[c.find('proto/name').text] = (c.find('proto/type').text, [Var(p) for p in c.findall('param') if ok(p)])
        names, types = [], []
        blocks = [f for f in r.findall('feature') if 'vulkan' in f.get('api').split(',') and float(f.get('number')) <= 1.3]
        blocks += [e for e in r.iter('extension') if e.get('name') in EXTENSIONS]
        for b in blocks:
            for q in b.findall('require'):
                if q.get('depends') and b.tag == 'extension' and 'VK_VERSION' not in q.get('depends'):
                    continue
                names += [c.get('name') for c in q.findall('command')]
                types += [t.get('name') for t in q.findall('type')]
        self.want = sorted({n for n in names if n in self.cmds and n not in BY_HAND})
        self.types = {self.real(t) for t in types}

    def real(self, t):
        while t in self.alias:
            t = self.alias[t]
        return t

    def declared(self, t):
        return re.search(r'\b%s\b' % t, self.header) is not None

    # ---------- kinds ----------
    def plain(self, t):
        """The same bytes on both sides, when it is a value"""
        t = self.real(t)
        if t == 'size_t' or t in self.disp:
            return False
        if t in self.members:
            return all(not m.stars and self.plain(m.type) for m in self.members[t])
        return self.cat.get(t) != 'funcpointer'

    def is_struct(self, t):
        return self.real(t) in self.members

    def wide(self, t):
        t = self.real(t)
        return t in W64 or t in self.flags64 or (self.cat.get(t) == 'handle' and t not in self.disp)

    def closure(self):
        """The structures that need a twin, nested ones first; and those the driver fills in"""
        need, out, order = set(), set(), []

        def visit(t):
            t = self.real(t)
            if t not in self.members or self.plain(t) or t in need or t == 'VkAllocationCallbacks' or not self.declared(t):
                return
            need.add(t)
            assert self.cat[t] == 'struct', f'union {t} needs a conversion by hand'
            for m in self.members[t]:
                visit(m.type)
            order.append(t)

        def mark(t):
            t = self.real(t)
            if t in need and t not in out:
                out.add(t)
                for m in self.members[t]:
                    if not m.stars:
                        mark(m.type)
        for c in (*self.want, *sorted(BY_HAND)):
            for p in self.cmds[c][1]:
                visit(p.type)
        chain = sorted(t for t in self.types if self.extends.get(t) and self.declared(t))
        for t in chain:
            visit(t)
        for c in self.want:
            for p in self.cmds[c][1]:
                if p.stars and not p.const:
                    mark(p.type)
        for t in chain:
            if any(self.real(e) in out for e in self.extends[t]):
                mark(t)
        self.need, self.out = need, out
        return order, chain

    # ---------- text ----------
    def fields32(self, t):
        for m in self.members[t]:
            d = ''.join(f'[{x}]' for x in m.dims)
            rt = self.real(m.type)
            if m.stars or rt == 'size_t' or rt in self.disp or self.cat.get(rt) == 'funcpointer':
                ty = 'uint32_t'
            elif rt in self.need:
                ty = rt + '_32'
            else:
                ty = m.type
            yield f'{ty} {m.name}{d};'

    def stype_of(self, t):
        ms = self.members[self.real(t)]
        return ms[0].stype if ms and ms[0].name == 'sType' else ''

    def ptr_in(self, var, g, scope):
        """The expression of a pointer the driver reads through; scope: how a length's name is written (s-> in a structure, nothing in a command)"""
        t = self.real(var.type)
        n = var.len
        if n and re.fullmatch(r'\w+', n):
            n = scope(n)
        if t == 'VkAllocationCallbacks' or self.cat.get(t) == 'funcpointer':
            return 'NULL'
        if var.stars == 2:
            assert t == 'char' and n, (var.name, t)
            return f'v_strs(A, {g}, {n})'
        if t in self.disp:
            return f'(const {t} *)v_objs(A, {g}, {n or 1})'
        if t in self.need:
            st = self.stype_of(t)
            if not n and st:
                return f'V_ONE({t}, {g}, {st})'
            return f'V_ARR({t}, {g}, {n or 1})'
        assert t != 'size_t', var.name
        return f'(void *)arm32_ptr({g})'

    def in_fn(self, t):
        b = []
        for m in self.members[t]:
            rt, f = self.real(m.type), m.name
            if m.name == 'pNext':
                b.append('d->pNext = v_chain(A, s->pNext);')
            elif m.stars:
                e = self.ptr_in(m, f's->{f}', lambda n: f's->{n}')
                c = READ_IF.get((t, f))
                b.append(f'd->{f} = {c} ? {e} : NULL;' if c else f'd->{f} = {e};')
            elif self.cat.get(rt) == 'funcpointer':
                b.append(f'd->{f} = NULL;')
            elif rt in self.need:
                b.append(f'for (size_t i = 0; i < sizeof d->{f} / sizeof *d->{f}; i++) in_{rt}(A, &s->{f}[i], &d->{f}[i]);' if m.dims else f'in_{rt}(A, &s->{f}, &d->{f});')
            elif rt in self.disp:
                b.append(f'd->{f} = ({rt})vk32_obj(s->{f});' if not m.dims else f'for (size_t i = 0; i < sizeof d->{f} / sizeof *d->{f}; i++) d->{f}[i] = ({rt})vk32_obj(s->{f}[i]);')
            elif m.dims:
                b.append(f'memcpy(d->{f}, s->{f}, sizeof d->{f});')
            else:
                b.append(f'd->{f} = s->{f};')
        return f'static void in_{t}(v_arena *A, const {t}_32 *s, {t} *d) {{ (void)A; ' + ' '.join(b) + ' }'

    def out_fn(self, t):
        b = []
        for m in self.members[t]:
            rt, f = self.real(m.type), m.name
            if m.name == 'sType' or m.stars or self.cat.get(rt) == 'funcpointer':
                continue
            if rt in self.need:
                b.append(f'for (size_t i = 0; i < sizeof d->{f} / sizeof *d->{f}; i++) out_{rt}(&s->{f}[i], &d->{f}[i]);' if m.dims else f'out_{rt}(&s->{f}, &d->{f});')
            elif rt in self.disp:
                b.append(f'd->{f} = vk32_token(s->{f});' if not m.dims else f'for (size_t i = 0; i < sizeof s->{f} / sizeof *s->{f}; i++) d->{f}[i] = vk32_token(s->{f}[i]);')
            elif rt == 'size_t':
                b.append(f'd->{f} = (uint32_t)s->{f};')
            elif m.dims:
                b.append(f'memcpy(d->{f}, s->{f}, sizeof d->{f});')
            else:
                b.append(f'd->{f} = s->{f};')
        if any(m.name == 'pNext' for m in self.members[t]):
            b.append('v_chain_out(s->pNext);')
        return f'static void out_{t}(const {t} *s, {t}_32 *d) {{ ' + ' '.join(b) + ' }'

    def command(self, name):
        ret, params = self.cmds[name]
        pre, post, args, sig, arena = [], [], [], [], False
        by_name = {p.name: p for p in params}

        def scope(n):
            return f'({n} ? (uint32_t)*{n} : 0)' if by_name[n].stars else n
        reads = []   # every argument is read first, in order; pointers are converted after the counts are known
        for p in params:
            t, n = self.real(p.type), p.name
            known = self.declared(p.type) or not p.type.startswith('Vk')
            cty = p.type if known else 'void'
            if p.stars or p.dims:
                reads.append('v_word(&r);' if t == 'VkAllocationCallbacks' else f'uint32_t g_{n} = v_word(&r);')
                sig.append(('const ' if p.const else '') + cty + ' ' + '*' * max(p.stars, 1) if p.stars < 2 else 'const char *const *')
                args.append(n)
                if not known or (self.plain(t) and p.stars < 2) or t == 'void':
                    pre.append(f'{sig[-1]}{n} = arm32_ptr(g_{n});')
                elif p.const or t == 'VkAllocationCallbacks':
                    e = self.ptr_in(p, f'g_{n}', scope)
                    arena |= 'A,' in e or 'V_' in e
                    pre.append(f'{sig[-1]}{n} = {e};')
                elif t == 'size_t':
                    pre.append(f'size_t v_{n} = g_{n} ? *(uint32_t *)arm32_ptr(g_{n}) : 0, *{n} = g_{n} ? &v_{n} : NULL;')
                    post.append(f'if (g_{n}) *(uint32_t *)arm32_ptr(g_{n}) = (uint32_t)v_{n};')
                else:
                    arena = True
                    cnt = p.len if '->' in p.len else scope(p.len) if p.len else '1'
                    pre.append(f'uint32_t c_{n} = {cnt};')
                    after = f'uint32_t m = {cnt}; if (m > c_{n}) m = c_{n};' if p.len and '->' not in p.len else f'uint32_t m = c_{n};'
                    if t in self.disp:
                        pre.append(f'{t} *{n} = g_{n} ? v_new(A, c_{n} * sizeof *{n}) : NULL;')
                        post.append(f'if (g_{n}) {{ {after} for (uint32_t i = 0; i < m; i++) ((uint32_t *)arm32_ptr(g_{n}))[i] = vk32_token({n}[i]); }}')
                    else:
                        # a structure with an sType names what follows it in pNext; one without is only written
                        pre.append(f'{t} *{n} = ' + (f'V_ARR({t}, g_{n}, c_{n});' if self.stype_of(t) else f'g_{n} ? v_new(A, c_{n} * sizeof *{n}) : NULL;'))
                        post.append(f'if (g_{n}) {{ {after} for (uint32_t i = 0; i < m; i++) out_{t}(&{n}[i], &(({t}_32 *)arm32_ptr(g_{n}))[i]); }}')
                continue
            sig.append(p.type)
            args.append(n)
            if t in self.disp:
                reads.append(f'{t} {n} = ({t})vk32_obj(v_word(&r));')
            elif t == 'float':
                reads.append(f'float {n} = v_float(&r);')
            elif self.wide(t):
                reads.append(f'{p.type} {n} = ({p.type})v_wide(&r);')
            else:
                assert not self.is_struct(t), (name, n)
                reads.append(f'{p.type} {n} = ({p.type})v_word(&r);')
        call = f'(({ret} (*)({", ".join(sig)}))fn)({", ".join(args)});'
        body = ['v_args r = {c, 0, 0, 0};'] + reads
        if arena:
            body.append('V_ARENA(A);')
        body += pre
        if ret == 'void':
            body.append(call)
        elif self.wide(ret):
            body.append(f'uint64_t ret = (uint64_t){call}')
        else:
            body.append(f'uint32_t ret = (uint32_t){call}')
        body += post
        if ret != 'void':
            body.append('c->r[0] = (uint32_t)ret;')
            if self.wide(ret):
                body.append('c->r[1] = (uint32_t)(ret >> 32);')
        if arena:
            body.append('v_done(A);')
        return f'static void c_{name}(arm32_ctx_t *c, void *fn) {{ ' + ' '.join(body) + ' }'

    def text(self):
        order, chain = self.closure()
        o = ['// Generated by dm/tools/gen_vk32.py from the Vulkan registry: do not edit (vk32_android.c includes it)', '#ifndef VK32_STRUCTS_ONLY',
             'static void *v_chain(v_arena *A, uint32_t g);', 'static void v_chain_out(const void *h);', '#endif']
        for t in order:
            o.append(f'typedef struct {{ ' + ' '.join(self.fields32(t)) + f' }} {t}_32;')
        o.append('#define VK32_STRUCTS(X) ' + ' '.join(f'X({t})' for t in order))
        o.append('#ifndef VK32_STRUCTS_ONLY')
        o += [self.in_fn(t) for t in order]
        o += [self.out_fn(t) for t in order if t in self.out]
        o.append('static int v_chain_one(v_arena *A, VkStructureType st, const void *s, void **d) {\n    switch ((int)st) {')
        o += [f'    case {self.stype_of(t)}: {{ {t} *x = v_link(A, sizeof *x, s); in_{t}(A, s, x); *d = x; return 1; }}' for t in chain]
        o.append('    default: return 0;\n    }\n}')
        o.append('static void v_chain_one_out(const void *s, void *d) {\n    switch ((int)((const VkBaseInStructure *)s)->sType) {')
        o += [f'    case {self.stype_of(t)}: out_{t}(s, d); return;' for t in chain if t in self.out]
        o.append('    default: return;\n    }\n}')
        o += [self.command(n) for n in self.want]
        o.append('static const vk32_ent vk32_gen[] = {')
        o += [f'    {{"{n}", c_{n}}},' for n in self.want]
        o += ['};', '#endif', '']
        return '\n'.join(o)


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    header = (DM / 'third_party/vulkan-headers/include/vulkan/vulkan_core.h').read_text(encoding='utf-8')
    out = DM / 'android/vk32_gen.h'
    g = Gen(argv[1], header)
    out.write_text(g.text(), encoding='utf-8', newline='\n')
    print(f'{out.name}: {len(g.want)} commands, {len(g.need)} structures converted, {len(g.out)} of them back')


if __name__ == '__main__':
    main(sys.argv)
