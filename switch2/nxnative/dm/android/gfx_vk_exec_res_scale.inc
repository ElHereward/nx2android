// ---------------- the 3D resolution (DM_VK_RES_SCALE, percent, 100 = off; the pause menu's 3D resolution row) ----------------
// The scene is drawn smaller than the game asks for, for any NVN game, without the game knowing: the texture object keeps its size and its image, and a pass whose
// attachments are all scene-sized (rs_fits) draws into small copies of them (vkimg_t.rs, vk_img_twin_size), its viewport and scissor scaled. Which of the two images
// holds the newest texels is rs_state: 0 the full one, 1 the small one, 2 both. A shader that only samples such a texture gets the small image (its coordinates run
// from 0 to 1 whatever the size); a shader that reads single texels or asks for the size takes a variant that reckons in the game's
// texels (gfx_vk_res_scale.c spv_texel_scale). Everything else gets the full one, which is first filled from the small one (vk_rs_use): such a shader no variant can be made of, a storage image, a copy, a clear, a CPU read. A shader of such a pass that reads gl_FragCoord takes a variant that
// multiplies it back to the game's pixels (pkey.fdz's upper bits). The window's own image is never small, so what a game draws straight into it (often the HUD) stays
// sharp. Colour arrays of up to 8 layers are scaled whole (Pokemon Pokopia's G-buffer draws into layers of one). Not scaled: multisampled targets, cubes, 3D and linear images, targets smaller than the scene, square ones (shadow maps; DM_VK_RES_SCALE_SHADOWS=1 draws depth-only ones of 2048 and more at the same percentage). A target that goes back and
// forth between its two images more than RS_SWAPS times in a present stays full-size from then on, and with it the passes that draw into it.
// A game that asks for DLSS draws its scene at the evaluation's input size and gathers it into a larger picture: only targets of the input's size are scaled then, the evaluation
// gathers from the small images (dlss_vk.c), and everything after it (effects, text, menus) keeps the full size.
// With 100 percent and no small image left nothing here does anything (rs_plan, g_rs_live)
enum { RS_SWAPS = 4 };
static int depth_scale(VkCommandBuffer cb, vkimg_t *s, vkimg_t *d, VkImageSubresourceLayers ss, VkImageSubresourceLayers ds, const p_copy_t2t *k);
int vk_rs_available(void) { return g_vkst.passes > 0; }   // the game draws through NVN (a Vulkan or GL game's passes are not ours)
// Views bound of the image that is no longer the newest go out of every cache with g_tex_gen. (State 2 is entered with both images equal: nothing bound is outdated)
extern uint64_t g_tex_gen;
static void rs_set(vkimg_t *im, int st) { if (im->rs_state == st) return; im->rs_state = st; if (st != 2) g_tex_gen++; }
static void rs_wrote(vkimg_t *att) { if (att && att->rs_of) rs_set(att->rs_of, 1); }   // a draw or clear of the open pass wrote this attachment
static int rs_blits(const vkimg_t *im) {   // 1: vkCmdBlitImage does its format, 2: linearly too
    VkFormatProperties p; vkGetPhysicalDeviceFormatProperties(V.pd, im->fmt, &p); VkFormatFeatureFlags f = p.optimalTilingFeatures;
    if (!(f & VK_FORMAT_FEATURE_BLIT_SRC_BIT) || !(f & VK_FORMAT_FEATURE_BLIT_DST_BIT)) return 0;
    return im->aspect == VK_IMAGE_ASPECT_COLOR_BIT && (f & VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT) ? 2 : 1;
}
static void rs_blit(vkimg_t *im, int up) {   // outside a pass: the small image's texels into the full one (up), or the other way
    vkimg_t *s = up ? im->rs : im, *d = up ? im : im->rs; VkCommandBuffer cb = vk_cmd(); int how = rs_blits(im);
    vk_tex_prepare(cb, s); vk_tex_prepare(cb, d); vk_img_barrier_all(cb);
    for (uint32_t l = 0; l < im->levels; l++) {
        VkImageSubresourceLayers sl = {im->aspect, l, 0, im->layers};
        int32_t sw = (int32_t)(s->w >> l ? s->w >> l : 1), sh = (int32_t)(s->h >> l ? s->h >> l : 1), dw = (int32_t)(d->w >> l ? d->w >> l : 1), dh = (int32_t)(d->h >> l ? d->h >> l : 1);
        if (how) { VkImageBlit r = {sl, {{0, 0, 0}, {sw, sh, 1}}, sl, {{0, 0, 0}, {dw, dh, 1}}};
            vkCmdBlitImage(cb, s->img, VK_IMAGE_LAYOUT_GENERAL, d->img, VK_IMAGE_LAYOUT_GENERAL, 1, &r, how == 2 ? VK_FILTER_LINEAR : VK_FILTER_NEAREST); }
        else { p_copy_t2t k; memset(&k, 0, sizeof k); k.sr.width = sw; k.sr.height = sh; k.dr.width = dw; k.dr.height = dh;   // (depth on a driver that blits none)
            if (!depth_scale(cb, s, d, sl, sl, &k)) VKRED_ONCE(190, "3D resolution: a depth target of format %d could not be scaled", im->fmt); }
    }
    vk_img_barrier_all(cb);
    if (im->rs_frame != g_tex_frame) { im->rs_frame = g_tex_frame; im->rs_swaps = 0; }
    if (++im->rs_swaps > RS_SWAPS && !im->rs_no) { im->rs_no = 1;
        VKLOG("3D resolution: target %ux%u format %d changed between its sizes more than %d times in a present: full-size from now on", im->w, im->h, im->fmt, RS_SWAPS); }
}
void vk_rs_use(vkimg_t *im, int write) {   // the full image is about to be read, or written (also in part), by something other than a pass
    if (!im || !im->rs) return;
    if (im->rs_state == 1) { if (S.pass_open) vk_end_pass(); rs_blit(im, 1); rs_set(im, 2); }
    if (write) rs_set(im, 0);
}
// Whether a target may be drawn small. What it is never changes; that the CPU wrote it (packaged) may come later
static int rs_fits(const tex_t *t, const vkimg_t *im) {
    const vkfmt_t *f = vk_fmt(t->d.format);
    return !im->rs_no && f && !f->compressed && !f->dec && ((t->d.target == 1 && im->vtype == VK_IMAGE_VIEW_TYPE_2D && im->layers == 1) || (t->d.target == 4 && im->vtype == VK_IMAGE_VIEW_TYPE_2D_ARRAY && im->layers <= 8 && im->aspect == VK_IMAGE_ASPECT_COLOR_BIT)) && im->samples <= 1 && im->d <= 1 && !im->packaged &&
           !((t->d.flags | im->flags) & (NVN_TEXTURE_FLAGS_DISPLAY | NVN_TEXTURE_FLAGS_LINEAR | NVN_TEXTURE_FLAGS_LINEAR_RENDER_TARGET | NVN_TEXTURE_FLAGS_SPARSE)) && ((vk_rs_scene_size(im->w, im->h) && vk_dlss_scene(im->w, im->h)) || (g_rs_shadows && vk_rs_shadow_size(im->w, im->h) && im->aspect == VK_IMAGE_ASPECT_DEPTH_BIT));
}
static uint32_t rs_dim(uint32_t n) { return g_rs_pct == 67 ? n * 2 / 3 : n * (uint32_t)g_rs_pct / 100; }   // (vk_rs_factor)
static int rs_make(vkimg_t *im) {   // its small image at today's percentage
    if (im->rs && im->rs_pct == (uint32_t)g_rs_pct) return 1;
    if (im->rs) { vk_rs_use(im, 1); vk_rs_drop(im); }
    uint32_t w = rs_dim(im->w), h = rs_dim(im->h), full = 1; while ((w > h ? w : h) >> full) full++;   // (rounded down: gl_FragCoord multiplied back stays inside the game's size)
    if (!rs_blits(im) && (im->aspect == VK_IMAGE_ASPECT_COLOR_BIT || im->fmt == VK_FORMAT_D16_UNORM)) { im->rs_no = 1; return 0; }   // (depth_scale takes the other depth formats)
    vkimg_t *s = im->levels <= full ? vk_img_twin_size(im, w, h) : NULL;
    if (!s) { im->rs_no = 1; VKLOG("3D resolution: no %ux%u image for a %ux%u target of format %d: full-size", w, h, im->w, im->h, im->fmt); return 0; }
    s->rs_of = im; s->pool = im->pool; s->off = im->off; s->size = im->size; s->flags = im->flags;   // (its storage: order_feedback finds an attachment by it)
    im->rs = s; im->rs_pct = (uint32_t)g_rs_pct; im->rs_state = 0; __atomic_fetch_add(&g_rs_live, 1, __ATOMIC_RELAXED);
    static int n; if (n++ < 24) VKLOG("3D resolution %d %%: target %ux%u format %d is drawn at %ux%u", g_rs_pct, im->w, im->h, im->fmt, w, h);
    return 1;
}
// Before a pass: 1 when it draws into the small images. All of its attachments or none: Vulkan draws them at one size
static int rs_plan(void) {
    g_rsp.on = 0;
    if ((g_rs_pct >= 100 && !g_rs_live)) return 0;
    vkimg_t *a[9]; int n = 0, ok = g_rs_pct < 100; uint32_t w = 0, h = 0;
    for (int i = 0; i <= 8 && ok; i++) {
        if (i < 8 ? i >= S.rt_n || !S.rt_has_col[i] : !S.rt_has_dep) continue;
        const tex_t *t = i < 8 ? &S.rt_col[i] : &S.rt_dep; const view_t *v = i < 8 ? (S.rt_has_cview[i] ? &S.rt_cview[i] : NULL) : S.rt_has_dview ? &S.rt_dview : NULL;
        vkimg_t *im = vk_tex_whole(t); if (!im) continue;
        uint32_t lv = v && v->set_levels ? v->base_level : 0, iw = im->w >> lv ? im->w >> lv : 1, ih = im->h >> lv ? im->h >> lv : 1;
        if (lv >= im->levels || !rs_fits(t, im) || (n && (iw != w || ih != h))) ok = 0;
        w = iw; h = ih; a[n++] = im;
    }
    for (int i = 0; i < n && ok; i++) ok = rs_make(a[i]);
    if (!ok || !n) return 0;
    g_rsp.on = 1; g_rsp.w = w; g_rsp.h = h;
    return 1;
}
// Before the pass begins on the GPU, its load ops known: the image each attachment draws into holds the newest texels where the pass goes on with them
static void rs_commit(void) {
    if (!g_rs_live) return;
    for (int i = 0; i < 9; i++) {
        vkimg_t *im = P_att[i].im; if (!im || im == &g_s0_image) continue;
        int load = 0, clear = 0;
        if (i < 8) { load = P_ca[i].imageView && P_ca[i].loadOp == VK_ATTACHMENT_LOAD_OP_LOAD; clear = !load; }
        else { const VkRenderingAttachmentInfo *z[2] = {P_ri.pDepthAttachment, P_ri.pStencilAttachment};
            for (int k = 0; k < 2; k++) if (z[k] && z[k]->imageView) { if (z[k]->loadOp == VK_ATTACHMENT_LOAD_OP_LOAD) load = 1; else clear = 1; } }
        if (im->rs_of) { vkimg_t *f = im->rs_of;
            if (f->rs_state == 0 && (load || f->levels > 1 || f->layers > 1)) { rs_blit(f, 0); rs_set(f, 2); }
            if (clear) rs_set(f, 1); }
        else if (im->rs) {   // drawn full-size this time
            // depth drawn small and gone on with at full size: its values are not those the same triangles give at the other size, so an equal test after a depth prepass fails in
            // stripes (Pokemon Pokopia's G-buffer). A depth target keeps one size: the full one from here on
            if (im->rs_state == 1 && load && i == 8 && g_rs_pct < 100 && !im->rs_no) { im->rs_no = 1; VKLOG("3D resolution: depth target %ux%u format %d is also drawn into at full size: full-size from now on", im->w, im->h, im->fmt); }
            if (im->rs_state == 1 && (load || im->levels > 1 || im->layers > 1)) rs_blit(im, 1);
            rs_set(im, 0);
            if (g_rs_pct >= 100) vk_rs_drop(im); }
    }
}
static int rs_texel(vkshader_t *s, int i) {   // binding i of the shader reads texels by their place or asks for the texture's size: 1 it needs the full image, 2 a variant reads the small one (spv_texel_scale)
    if (!s->rs_known) { uint16_t b[64]; int n = s->nbind < 64 ? s->nbind : 64; for (int k = 0; k < n; k++) b[k] = s->b[k].binding;
        s->rs_texel = s->spv ? spv_texel_bindings(s->spv, s->nspv, b, n) : ~0ull; s->rs_coord = s->stage == 1 && s->spv && spv_uses_frag_coord(s->spv, s->nspv); s->rs_known = 1;
        if (s->rs_texel && s->spv && s->nbind <= 64) { uint32_t n2 = 0, *w2 = spv_texel_scale(s->spv, s->nspv, b, n, ~0ull, 0.5f, &n2); s->rs_fix = w2 != NULL; free(w2); } }
    if (g_up_fs_n && !g_rsp.on && up_fs_named(s->key) && vk_rs_scene_size((uint32_t)S.pass_w, (uint32_t)S.pass_h)) return 0;   // a filter that enlarges the small picture steps by the picture's real texels
    return i >= 64 || (s->rs_texel >> i & 1) ? s->rs_fix && i < 64 ? 2 : 1 : 0;
}
static void rs_note_scene(vkshader_t *s, int i, const vkimg_t *im) {   // stage_set: binding i holds an image the 3D resolution draws small, or would
    if (i < 64 && !(s->rs_scene >> i & 1) && im && (im->rs_of || (!im->rs_no && !im->packaged && im->samples <= 1 && im->d <= 1 && im->layers == 1 && vk_rs_scene_size(im->w, im->h)))) s->rs_scene |= 1ull << i;
}
// Super resolution (the pause menu's row, DM_VK_SR): the draw that puts the finished scene into a larger full-size target, usually the window, reads the small picture once
// and nothing else. Its fragment shader takes a variant with that read replaced by shaders/rs_up.frag: edges smoothed, enlarged and sharpened in the game's own draw, without
// a pass or an image more; what the game draws over it (text, menus) is not touched. Whether the shader is such a one is told by its code (spv_upscale)
static uint32_t rs_up(vkshader_t *s, const vkimg_t *small) {   // 0, or what the pipeline key says of the picture (g_num_up)
    if ((int)small->w >= (int)S.pass_w || small->aspect != VK_IMAGE_ASPECT_COLOR_BIT || rs_blits(small) != 2) return 0;
    if (!s->up_known) { uint32_t n, *w = s->spv ? spv_upscale(s->spv, s->nspv, NULL, 0, 0, 0, &n) : NULL; s->up_known = w ? 1 : 2; free(w);
        if (w) VKLOG("3D resolution: shader %016llx enlarges the %ux%u picture (format %d) into %dx%d: Super resolution works there", (unsigned long long)s->key, small->w, small->h, small->fmt, (int)S.pass_w, (int)S.pass_h); }
    const int own = up_fs_named(s->key);
    if (s->up_known != 1 && !own) return 0;
    const VkFormat f = small->fmt;   // linear light: floats, and sRGB, which the sampler decodes
    return 1 | (uint32_t)own << 5 | (uint32_t)(f == VK_FORMAT_R8G8B8A8_SRGB || f == VK_FORMAT_B8G8R8A8_SRGB || f == VK_FORMAT_R16G16B16A16_SFLOAT || f == VK_FORMAT_B10G11R11_UFLOAT_PACK32 || f == VK_FORMAT_R32G32B32A32_SFLOAT) << 4;
}
static uint32_t rs_up_key(uint32_t up) { return vk_sr_on() ? up | (uint32_t)((vk_sr_sharp() + 12) / 25) << 1 : 0; }   // with the Sharpness of now, in quarters
static uint32_t rs_variant(vkshader_t *fs) { return g_rsp.on && fs && ((void)rs_texel(fs, 0), fs->rs_coord) ? (uint32_t)g_rs_pct << 8 : 0; }   // pkey.fdz's upper bits: gl_FragCoord in the game's pixels
// A whole texture copied into another of the same size and format (a grab of the scene, a copy of its depth) while its small image is the newest: small to small
static int rs_copy(const p_copy_t2t *c, vkimg_t *s, vkimg_t *d) {
    if (s == d || !s->rs || s->rs_state != 1 || g_rs_pct >= 100 || s->rs_pct != (uint32_t)g_rs_pct || c->src->d.format != c->dst->d.format || s->fmt != d->fmt || s->w != d->w || s->h != d->h || s->levels != 1 || s->layers != 1 || d->layers != 1 ||
        d->levels != 1 || (c->flags & ~3u) || c->has_sv || c->has_dv || c->sr.xoffset || c->sr.yoffset || c->sr.zoffset || c->dr.xoffset || c->dr.yoffset || c->dr.zoffset || c->sr.width != (int32_t)s->w || c->sr.height != (int32_t)s->h ||
        c->dr.width != (int32_t)d->w || c->dr.height != (int32_t)d->h || !rs_fits(c->dst, d)) return 0;
    if (S.pass_open) vk_end_pass();
    if (!rs_make(d)) return 0;
    VkCommandBuffer cb = vk_cmd(); vk_tex_prepare(cb, s->rs); vk_tex_prepare(cb, d->rs); vk_img_barrier_all(cb);
    VkImageSubresourceLayers l = {s->aspect, 0, 0, 1}; VkImageCopy r = {l, {0, 0, 0}, l, {0, 0, 0}, {s->rs->w, s->rs->h, 1}};
    vkCmdCopyImage(cb, s->rs->img, VK_IMAGE_LAYOUT_GENERAL, d->rs->img, VK_IMAGE_LAYOUT_GENERAL, 1, &r); vk_img_barrier_all(cb);
    d->gpu_w = 1; rs_set(d, 1);
    return 1;
}
