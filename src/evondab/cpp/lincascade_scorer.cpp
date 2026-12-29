// Native C++17 Bitpacked F2-Linearization-Cascade Scorer for LinCascade-GP.
// Implements Theorem 1 (value-independent GF(2) linear closure, 0% redundant guesses),
// Proposition 1 (two-sided unit-lineral collapse: pair_force = min(c+, c-)),
// implicit 2-variable XOR-bridge synthesis, all 14 dynamic residual features,
// and safe GP AST evaluation (score_tree, pol_tree).
//
// STRICT ANTI-LEAKAGE INVARIANT:
//   ALL `c` comment lines are skipped unconditionally.
//
// Usage:
//   lincascade_scorer <xnf_path> <genome_json_path> <gp_len> <pool_mode:lineral|single|static_single> [max_pool=80]
//   Output (single JSON line):
//     {"gp":["..."],"parse_ms":...,"sim_ms":...,"n_multi":...,"n_red_skipped":...,"n_red_emitted":...,"rank_gain":...,"exact_yield":...}

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace {

constexpr int NUM_FEATS = 14;

// ---------- Minimal Zero-Dependency JSON Parser ----------
struct JVal {
    enum Type { Null, Bool, Num, Str, Arr, Obj } type = Null;
    bool b = false;
    double n = 0.0;
    std::string s;
    std::vector<JVal> a;
    std::unordered_map<std::string, JVal> o;

    const JVal* get(const std::string& k) const {
        auto it = o.find(k);
        return (it == o.end()) ? nullptr : &it->second;
    }
};

struct JParser {
    const std::string& src;
    size_t i = 0;

    void ws() {
        while (i < src.size() && (src[i] == ' ' || src[i] == '\t' || src[i] == '\r' || src[i] == '\n')) ++i;
    }
    char peek() { ws(); return i < src.size() ? src[i] : '\0'; }

    std::string parse_str() {
        ws();
        std::string out;
        if (i >= src.size() || src[i] != '"') return out;
        ++i;
        while (i < src.size() && src[i] != '"') {
            if (src[i] == '\\' && i + 1 < src.size()) {
                ++i;
                if (src[i] == 'n') out.push_back('\n');
                else if (src[i] == 't') out.push_back('\t');
                else out.push_back(src[i]);
            } else {
                out.push_back(src[i]);
            }
            ++i;
        }
        if (i < src.size()) ++i;
        return out;
    }

    JVal parse() {
        char c = peek();
        JVal v;
        if (c == '{') {
            v.type = JVal::Obj;
            ++i;
            if (peek() == '}') { ++i; return v; }
            while (i < src.size()) {
                std::string k = parse_str();
                if (peek() == ':') ++i;
                v.o.emplace(std::move(k), parse());
                char d = peek();
                if (d == ',') { ++i; continue; }
                if (d == '}') { ++i; break; }
                break;
            }
        } else if (c == '[') {
            v.type = JVal::Arr;
            ++i;
            if (peek() == ']') { ++i; return v; }
            while (i < src.size()) {
                v.a.push_back(parse());
                char d = peek();
                if (d == ',') { ++i; continue; }
                if (d == ']') { ++i; break; }
                break;
            }
        } else if (c == '"') {
            v.type = JVal::Str;
            v.s = parse_str();
        } else if (c == 't' && src.compare(i, 4, "true") == 0) {
            v.type = JVal::Bool; v.b = true; i += 4;
        } else if (c == 'f' && src.compare(i, 5, "false") == 0) {
            v.type = JVal::Bool; v.b = false; i += 5;
        } else if (c == 'n' && src.compare(i, 4, "null") == 0) {
            v.type = JVal::Null; i += 4;
        } else {
            v.type = JVal::Num;
            size_t start = i;
            while (i < src.size() && (std::isdigit(static_cast<unsigned char>(src[i])) || src[i] == '-' || src[i] == '+' || src[i] == '.' || src[i] == 'e' || src[i] == 'E')) ++i;
            v.n = std::strtod(src.substr(start, i - start).c_str(), nullptr);
        }
        return v;
    }
};

// ---------- GP AST ----------
struct GPNode {
    std::string kind;
    float value = 0.0f;
    int feat_idx = 0;
    std::vector<GPNode> children;

    static GPNode from_json(const JVal& j) {
        GPNode nd;
        if (auto p = j.get("kind")) nd.kind = p->s;
        if (auto p = j.get("value"); p && p->type == JVal::Num) nd.value = static_cast<float>(p->n);
        if (auto p = j.get("feat_idx"); p && p->type == JVal::Num) nd.feat_idx = static_cast<int>(p->n);
        if (auto p = j.get("children"); p && p->type == JVal::Arr) {
            for (const auto& ch : p->a) nd.children.push_back(from_json(ch));
        }
        return nd;
    }

    static inline float clip(float x) {
        if (!std::isfinite(x)) return 0.0f;
        if (x > 1e4f) return 1e4f;
        if (x < -1e4f) return -1e4f;
        return x;
    }

    float eval(const float* row) const {
        if (kind == "const") return value;
        if (kind == "feat") return (feat_idx >= 0 && feat_idx < NUM_FEATS) ? row[feat_idx] : 0.0f;
        if (kind == "NEG") return clip(-children[0].eval(row));
        if (kind == "ABS") return clip(std::fabs(children[0].eval(row)));
        if (kind == "LOG1P") return clip(std::log1pf(std::fabs(children[0].eval(row))));
        if (kind == "SQRT_ABS") return clip(std::sqrt(std::fabs(children[0].eval(row))));
        float a = children[0].eval(row);
        float b = children.size() > 1 ? children[1].eval(row) : 0.0f;
        if (kind == "ADD") return clip(a + b);
        if (kind == "SUB") return clip(a - b);
        if (kind == "MUL") return clip(a * b);
        if (kind == "SAFE_DIV") {
            float denom = (std::fabs(b) < 1e-3f) ? ((b < 0.0f) ? -1e-3f : 1e-3f) : b;
            return clip(a / denom);
        }
        if (kind == "MIN") return clip(std::min(a, b));
        if (kind == "MAX") return clip(std::max(a, b));
        if (kind == "IF_POS") {
            float c = children.size() > 2 ? children[2].eval(row) : 0.0f;
            return clip(a > 0.0f ? b : c);
        }
        return 0.0f;
    }
};

// ---------- Arbitrary-Width Sparse-Friendly Bitpacked GF(2) Row-Echelon Basis ----------
// Stores each row as sorted non-zero uint32_t bit indices (or dense uint64_t words for fast XOR).
// For Ascon-scale instances (~5k-20k vars), sparse sorted uint32_t vectors OR compact word sets
// are blazingly fast; we use sorted uint32_t index vectors (symmetric difference = linear merge!).
struct SparseRow {
    std::vector<uint32_t> bits; // strictly descending so bits[0] is pivot!

    bool empty() const { return bits.empty(); }
    uint32_t pivot() const { return bits[0]; }

    static void xor_into(std::vector<uint32_t>& dst, const std::vector<uint32_t>& src, std::vector<uint32_t>& tmp) {
        tmp.clear();
        size_t i = 0, j = 0;
        const size_t n = dst.size(), m = src.size();
        while (i < n && j < m) {
            uint32_t a = dst[i], b = src[j];
            if (a > b) { tmp.push_back(a); ++i; }
            else if (b > a) { tmp.push_back(b); ++j; }
            else { ++i; ++j; }
        }
        while (i < n) tmp.push_back(dst[i++]);
        while (j < m) tmp.push_back(src[j++]);
        dst.swap(tmp);
    }
};

// Hashable lineral vector (sorted ascending var IDs)
struct VecHash {
    size_t operator()(const std::vector<int>& v) const noexcept {
        uint64_t h = 14695981039346656037ULL;
        for (int x : v) {
            h ^= static_cast<uint64_t>(x) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
        }
        return static_cast<size_t>(h);
    }
};

struct GF2Basis {
    std::unordered_map<uint32_t, std::vector<uint32_t>> echelon;
    mutable std::vector<uint32_t> tmp;

    size_t rank() const { return echelon.size(); }

    void reduce_vec(std::vector<uint32_t>& r) const {
        while (!r.empty()) {
            auto it = echelon.find(r[0]);
            if (it == echelon.end()) return;
            SparseRow::xor_into(r, it->second, tmp);
        }
    }

    bool is_determined(const std::vector<uint32_t>& bits) const {
        if (bits.empty()) return true;
        std::vector<uint32_t> r = bits;
        reduce_vec(r);
        return r.empty();
    }

    bool add(const std::vector<uint32_t>& bits) {
        if (bits.empty()) return false;
        std::vector<uint32_t> r = bits;
        reduce_vec(r);
        if (r.empty()) return false;
        uint32_t p = r[0];
        echelon.emplace(p, std::move(r));
        return true;
    }
};

static inline std::pair<std::vector<int>, uint8_t> parse_lineral_token(const std::string& tok) {
    bool neg = false;
    size_t pos = 0;
    if (!tok.empty() && tok[0] == '-') { neg = true; pos = 1; }
    std::vector<int> raw;
    raw.reserve(4);
    while (pos < tok.size()) {
        size_t next = tok.find('+', pos);
        std::string part = (next == std::string::npos) ? tok.substr(pos) : tok.substr(pos, next - pos);
        if (!part.empty()) {
            int v = 0;
            if (part[0] == '-') { neg = !neg; v = std::atoi(part.c_str() + 1); }
            else v = std::atoi(part.c_str());
            if (v > 0) raw.push_back(v);
        }
        if (next == std::string::npos) break;
        pos = next + 1;
    }
    std::sort(raw.begin(), raw.end());
    std::vector<int> out;
    out.reserve(raw.size());
    for (size_t i = 0; i < raw.size(); ) {
        size_t j = i;
        while (j < raw.size() && raw[j] == raw[i]) ++j;
        if (((j - i) & 1u) == 1u) out.push_back(raw[i]);
        i = j;
    }
    return {std::move(out), neg ? 1 : 0};
}

static inline std::string format_lineral(const std::vector<int>& vs, bool is_neg) {
    if (vs.empty()) return "0";
    std::string out;
    if (is_neg) out.push_back('-');
    for (size_t i = 0; i < vs.size(); ++i) {
        if (i > 0) out.push_back('+');
        out += std::to_string(vs[i]);
    }
    return out;
}

struct LitRef {
    int lin_id;
    uint8_t is_neg;
};

struct Snapshot {
    int n_vars = 0;
    std::unordered_map<int, uint32_t> var_to_bit;
    std::vector<int> bit_to_var;
    std::unordered_map<std::vector<int>, int, VecHash> lin_map;
    std::vector<std::vector<int>> lin_vars;      // ascending original var IDs
    std::vector<std::vector<uint32_t>> lin_bits; // descending compact bit IDs
    GF2Basis initial_basis;
    std::vector<std::vector<int>> raw_xors;      // original var IDs, len >= 2
    std::vector<std::vector<LitRef>> nl_clauses;
    std::vector<int> cand_single; // lin_ids
    std::vector<int> cand_multi;  // lin_ids
    double parse_ms = 0.0;

    int intern_lin(const std::vector<int>& vs) {
        auto it = lin_map.find(vs);
        if (it != lin_map.end()) return it->second;
        int id = static_cast<int>(lin_vars.size());
        lin_map.emplace(vs, id);
        lin_vars.push_back(vs);
        std::vector<uint32_t> bits;
        bits.reserve(vs.size());
        for (int v : vs) {
            auto vit = var_to_bit.find(v);
            uint32_t b;
            if (vit == var_to_bit.end()) {
                b = static_cast<uint32_t>(bit_to_var.size());
                var_to_bit.emplace(v, b);
                bit_to_var.push_back(v);
            } else {
                b = vit->second;
            }
            bits.push_back(b);
        }
        std::sort(bits.begin(), bits.end(), std::greater<uint32_t>());
        lin_bits.push_back(std::move(bits));
        return id;
    }
};

Snapshot parse_xnf(const std::string& path, int max_single = 100, int max_multi = 60) {
    auto t0 = std::chrono::steady_clock::now();
    Snapshot sn;
    std::ifstream in(path);
    std::string line;
    std::unordered_map<int, int> pos_cnt, neg_cnt, bin_cnt;
    std::unordered_map<int, int> var_nl_cnt, var_xor_cnt;

    std::vector<std::string> toks;
    toks.reserve(8);
    while (std::getline(in, line)) {
        size_t a = line.find_first_not_of(" \t\r\n");
        if (a == std::string::npos || line[a] == 'c') continue;
        if (line[a] == 'p') {
            std::istringstream iss(line.substr(a));
            std::string p, fmt;
            iss >> p >> fmt >> sn.n_vars;
            continue;
        }
        toks.clear();
        size_t pos = a;
        while (pos < line.size()) {
            size_t sp = line.find_first_of(" \t\r\n", pos);
            std::string tk = (sp == std::string::npos) ? line.substr(pos) : line.substr(pos, sp - pos);
            if (!tk.empty() && tk != "0") toks.push_back(std::move(tk));
            if (sp == std::string::npos) break;
            pos = line.find_first_not_of(" \t\r\n", sp);
            if (pos == std::string::npos) break;
        }
        if (toks.empty()) continue;
        if (toks.size() == 1) {
            auto [vs, _neg] = parse_lineral_token(toks[0]);
            if (vs.empty()) continue;
            int lid = sn.intern_lin(vs);
            sn.initial_basis.add(sn.lin_bits[lid]);
            if (vs.size() >= 2) {
                if (sn.raw_xors.size() < 6000) sn.raw_xors.push_back(vs);
                for (int v : vs) var_xor_cnt[v] += 1;
            }
        } else {
            std::vector<LitRef> cl;
            cl.reserve(toks.size());
            bool is_bin = (toks.size() == 2);
            for (const auto& tk : toks) {
                auto [vs, neg] = parse_lineral_token(tk);
                if (vs.empty()) continue;
                int lid = sn.intern_lin(vs);
                cl.push_back({lid, neg});
                if (neg) neg_cnt[lid] += 1; else pos_cnt[lid] += 1;
                if (is_bin) bin_cnt[lid] += 1;
                for (int v : vs) var_nl_cnt[v] += 1;
            }
            if (!cl.empty()) sn.nl_clauses.push_back(std::move(cl));
        }
    }

    // Rank single vars
    std::vector<int> all_vs;
    all_vs.reserve(sn.var_to_bit.size());
    for (const auto& kv : sn.var_to_bit) all_vs.push_back(kv.first);
    std::sort(all_vs.begin(), all_vs.end(), [&](int u, int v) {
        int su = var_nl_cnt[u] * 2 + var_xor_cnt[u];
        int sv = var_nl_cnt[v] * 2 + var_xor_cnt[v];
        if (su != sv) return su > sv;
        return u < v;
    });
    for (int v : all_vs) {
        uint32_t b = sn.var_to_bit[v];
        std::vector<uint32_t> one = {b};
        if (!sn.initial_basis.is_determined(one)) {
            int lid = sn.intern_lin({v});
            sn.cand_single.push_back(lid);
            if (static_cast<int>(sn.cand_single.size()) >= max_single) break;
        }
    }

    // Rank explicit multi-var linerals
    std::vector<int> all_multi;
    for (int lid = 0; lid < static_cast<int>(sn.lin_vars.size()); ++lid) {
        if (sn.lin_vars[lid].size() >= 2) all_multi.push_back(lid);
    }
    std::sort(all_multi.begin(), all_multi.end(), [&](int a, int b) {
        int pa = pos_cnt[a], na = neg_cnt[a], pb = pos_cnt[b], nb = neg_cnt[b];
        int sa = std::min(pa, na) * (pa + na) * 4 + bin_cnt[a] * 2 + (pa + na);
        int sb = std::min(pb, nb) * (pb + nb) * 4 + bin_cnt[b] * 2 + (pb + nb);
        if (sa != sb) return sa > sb;
        return a < b;
    });
    std::unordered_set<std::vector<uint32_t>, VecHash> seen_red_dummy; // use string key for reduced rows
    std::unordered_set<std::string> seen_red;
    auto key_of = [](const std::vector<uint32_t>& r) {
        std::string s;
        s.reserve(r.size() * 6);
        for (uint32_t x : r) { s += std::to_string(x); s.push_back(','); }
        return s;
    };
    for (int lid : all_multi) {
        std::vector<uint32_t> r = sn.lin_bits[lid];
        sn.initial_basis.reduce_vec(r);
        if (!r.empty()) {
            std::string rk = key_of(r);
            if (seen_red.insert(rk).second) {
                sn.cand_multi.push_back(lid);
                if (static_cast<int>(sn.cand_multi.size()) >= max_multi) break;
            }
        }
    }

    // Implicit 2-variable XOR-bridge synthesis (matches Python cascade_sim.py)
    if (static_cast<int>(sn.cand_multi.size()) < max_multi && !sn.raw_xors.empty()) {
        std::unordered_map<uint64_t, int> pair_cnt;
        for (const auto& vs : sn.raw_xors) {
            if (vs.size() >= 3 && vs.size() <= 4) {
                std::vector<int> undet;
                for (int v : vs) {
                    auto it = sn.var_to_bit.find(v);
                    if (it != sn.var_to_bit.end() && !sn.initial_basis.is_determined({it->second})) {
                        undet.push_back(v);
                    }
                }
                if (undet.size() >= 2 && undet.size() <= 4) {
                    std::sort(undet.begin(), undet.end());
                    for (size_t i = 0; i < undet.size(); ++i) {
                        for (size_t j = i + 1; j < undet.size(); ++j) {
                            uint64_t pk = (static_cast<uint64_t>(undet[i]) << 32) | static_cast<uint64_t>(undet[j]);
                            pair_cnt[pk] += 1;
                        }
                    }
                }
            }
        }
        std::vector<std::pair<uint64_t, int>> ranked(pair_cnt.begin(), pair_cnt.end());
        std::sort(ranked.begin(), ranked.end(), [&](const auto& a, const auto& b) {
            int au = static_cast<int>(a.first >> 32), av = static_cast<int>(a.first & 0xFFFFFFFFULL);
            int bu = static_cast<int>(b.first >> 32), bv = static_cast<int>(b.first & 0xFFFFFFFFULL);
            int sa = a.second * 10 + var_nl_cnt[au] + var_nl_cnt[av];
            int sb = b.second * 10 + var_nl_cnt[bu] + var_nl_cnt[bv];
            if (sa != sb) return sa > sb;
            return a.first < b.first;
        });
        for (const auto& [pk, _c] : ranked) {
            int u = static_cast<int>(pk >> 32), v = static_cast<int>(pk & 0xFFFFFFFFULL);
            int lid = sn.intern_lin({u, v});
            std::vector<uint32_t> r = sn.lin_bits[lid];
            sn.initial_basis.reduce_vec(r);
            if (!r.empty()) {
                std::string rk = key_of(r);
                if (seen_red.insert(rk).second) {
                    sn.cand_multi.push_back(lid);
                    if (static_cast<int>(sn.cand_multi.size()) >= max_multi) break;
                }
            }
        }
    }

    auto t1 = std::chrono::steady_clock::now();
    sn.parse_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    return sn;
}

struct SimResult {
    std::vector<std::string> gp;
    int n_multi = 0;
    int n_red_skipped = 0;
    int n_red_emitted = 0;
    int rank_gain = 0;
    double exact_yield = 0.0;
    double sim_ms = 0.0;
};

SimResult run_cascade(const Snapshot& sn, const GPNode& score_tree, const GPNode& pol_tree,
                      int gp_len, const std::string& pool_mode, int allowed_max_pool) {
    auto t0 = std::chrono::steady_clock::now();
    SimResult sr;
    if (gp_len <= 0) {
        sr.sim_ms = 0.0;
        return sr;
    }

    std::vector<int> cands;
    if (pool_mode == "single" || pool_mode == "static_single") {
        int n = std::min(static_cast<int>(sn.cand_single.size()), allowed_max_pool);
        cands.assign(sn.cand_single.begin(), sn.cand_single.begin() + n);
    } else {
        int n_m = std::min(static_cast<int>(sn.cand_multi.size()), allowed_max_pool / 2);
        int n_s = std::min(static_cast<int>(sn.cand_single.size()), allowed_max_pool - n_m);
        cands.reserve(n_s + n_m);
        cands.insert(cands.end(), sn.cand_single.begin(), sn.cand_single.begin() + n_s);
        cands.insert(cands.end(), sn.cand_multi.begin(), sn.cand_multi.begin() + n_m);
    }
    if (cands.empty()) return sr;

    std::unordered_set<int> cand_set(cands.begin(), cands.end());
    std::unordered_set<int> cand_var_set;
    for (int lid : cands) for (int v : sn.lin_vars[lid]) cand_var_set.insert(v);

    std::vector<int> rel_cl;
    for (int ci = 0; ci < static_cast<int>(sn.nl_clauses.size()); ++ci) {
        for (const auto& lr : sn.nl_clauses[ci]) {
            if (cand_set.count(lr.lin_id)) { rel_cl.push_back(ci); break; }
        }
    }
    std::vector<int> rel_xr;
    for (int xi = 0; xi < static_cast<int>(sn.raw_xors.size()); ++xi) {
        for (int v : sn.raw_xors[xi]) {
            if (cand_var_set.count(v)) { rel_xr.push_back(xi); break; }
        }
    }

    GF2Basis basis = sn.initial_basis;
    const size_t init_rank = basis.rank();
    std::unordered_map<int, uint8_t> det_lin_cache;
    std::unordered_map<int, uint8_t> det_var_cache;

    auto compute_feats = [&](const std::vector<int>& cur_cands, std::vector<float>& mat) {
        const int M = static_cast<int>(cur_cands.size());
        mat.assign(M * NUM_FEATS, 0.0f);
        std::unordered_map<int, int> cidx;
        cidx.reserve(M * 2);
        for (int i = 0; i < M; ++i) cidx.emplace(cur_cands[i], i);

        std::unordered_map<int, int> pos_c, neg_c, bin_c, collapse_c, sat_cnt;
        std::unordered_map<int, float> sat_sum;
        std::unordered_map<int, std::vector<int>> neighbors;

        std::vector<int> rem;
        for (int ci : rel_cl) {
            const auto& cl = sn.nl_clauses[ci];
            if (cl.empty()) continue;
            int det_here = 0;
            rem.clear();
            for (const auto& lr : cl) {
                auto it = det_lin_cache.find(lr.lin_id);
                bool d;
                if (it == det_lin_cache.end()) {
                    d = basis.is_determined(sn.lin_bits[lr.lin_id]);
                    det_lin_cache.emplace(lr.lin_id, d ? 1 : 0);
                } else {
                    d = (it->second != 0);
                }
                if (d) ++det_here;
                else {
                    rem.push_back(lr.lin_id);
                    if (lr.is_neg) neg_c[lr.lin_id] += 1; else pos_c[lr.lin_id] += 1;
                }
            }
            int rl = static_cast<int>(rem.size());
            if (rl == 0) continue;
            float sat_frac = static_cast<float>(det_here) / static_cast<float>(cl.size());
            for (int lid : rem) {
                if (cidx.count(lid)) {
                    if (rl == 2) { bin_c[lid] += 1; collapse_c[lid] += 2; }
                    else if (rl == 1) collapse_c[lid] += 3;
                    else collapse_c[lid] += 1;
                    sat_sum[lid] += sat_frac;
                    sat_cnt[lid] += 1;
                    if (rl <= 4) {
                        auto& nb = neighbors[lid];
                        if (nb.size() < 12) {
                            for (int o : rem) if (o != lid) { nb.push_back(o); if (nb.size() >= 12) break; }
                        }
                    }
                }
            }
        }

        std::unordered_map<int, std::vector<int>> v2c;
        for (int lid : cur_cands) for (int v : sn.lin_vars[lid]) v2c[v].push_back(lid);

        std::unordered_map<int, int> lin_deg, equiv_c;
        std::unordered_map<int, float> lin_len_sum, lin_len_min, gf2_piv;
        std::vector<int> free_vs;
        std::unordered_set<int> hit;
        for (int xi : rel_xr) {
            const auto& vs = sn.raw_xors[xi];
            free_vs.clear();
            for (int v : vs) {
                auto vit = sn.var_to_bit.find(v);
                if (vit == sn.var_to_bit.end()) continue;
                auto it = det_var_cache.find(v);
                bool d;
                if (it == det_var_cache.end()) {
                    d = basis.is_determined({vit->second});
                    det_var_cache.emplace(v, d ? 1 : 0);
                } else d = (it->second != 0);
                if (!d) free_vs.push_back(v);
            }
            int k = static_cast<int>(free_vs.size());
            if (k < 2) continue;
            float inv_k = 1.0f / static_cast<float>(k);
            hit.clear();
            for (int v : free_vs) {
                auto it = v2c.find(v);
                if (it != v2c.end()) for (int lid : it->second) hit.insert(lid);
            }
            for (int lid : hit) {
                lin_deg[lid] += 1;
                lin_len_sum[lid] += static_cast<float>(k);
                auto pm = lin_len_min.find(lid);
                if (pm == lin_len_min.end() || k < pm->second) lin_len_min[lid] = static_cast<float>(k);
                gf2_piv[lid] += inv_k;
                if (k <= 3) equiv_c[lid] += 1;
            }
        }

        for (int i = 0; i < M; ++i) {
            int lid = cur_cands[i];
            int pc = pos_c[lid], nc = neg_c[lid];
            int nld = pc + nc;
            int pf = std::min(pc, nc);
            int ld = lin_deg[lid];
            int hw = static_cast<int>(sn.lin_vars[lid].size());
            float two_hop = 0.0f;
            auto nit = neighbors.find(lid);
            if (nit != neighbors.end() && !nit->second.empty()) {
                float s = 0.0f;
                for (int nb : nit->second) s += static_cast<float>(pos_c[nb] + neg_c[nb]);
                two_hop = s / static_cast<float>(nit->second.size());
            }
            float* r = &mat[i * NUM_FEATS];
            r[0] = static_cast<float>(ld);
            r[1] = ld > 0 ? (lin_len_sum[lid] / static_cast<float>(ld)) : 0.0f;
            r[2] = ld > 0 ? lin_len_min[lid] : 0.0f;
            r[3] = static_cast<float>(nld);
            r[4] = static_cast<float>(bin_c[lid]);
            r[5] = static_cast<float>(pf);
            r[6] = static_cast<float>(std::abs(pc - nc)) / (static_cast<float>(nld) + 1.0f);
            r[7] = gf2_piv[lid];
            r[8] = std::log1pf(static_cast<float>(hw));
            r[9] = static_cast<float>(collapse_c[lid]);
            r[10] = static_cast<float>(equiv_c[lid]);
            r[11] = sat_cnt[lid] > 0 ? (sat_sum[lid] / static_cast<float>(sat_cnt[lid])) : 0.0f;
            r[12] = two_hop;
            r[13] = 0.0f;
        }
        for (int j = 0; j < NUM_FEATS; ++j) {
            if (j == 6 || j == 11 || j == 13) continue;
            float mx = 0.0f;
            for (int i = 0; i < M; ++i) mx = std::max(mx, std::fabs(mat[i * NUM_FEATS + j]));
            if (mx > 1e-9f) {
                float inv = 1.0f / mx;
                for (int i = 0; i < M; ++i) mat[i * NUM_FEATS + j] *= inv;
            }
        }
    };

    std::vector<float> mat;
    if (pool_mode == "static_single") {
        compute_feats(cands, mat);
        int M = static_cast<int>(cands.size());
        std::vector<int> idx(M);
        for (int i = 0; i < M; ++i) idx[i] = i;
        std::vector<float> sc(M), po(M);
        for (int i = 0; i < M; ++i) {
            sc[i] = score_tree.eval(&mat[i * NUM_FEATS]);
            po[i] = pol_tree.eval(&mat[i * NUM_FEATS]);
        }
        std::stable_sort(idx.begin(), idx.end(), [&](int a, int b) { return sc[a] > sc[b]; });
        int lim = std::min(gp_len, M);
        for (int k = 0; k < lim; ++k) {
            int i = idx[k];
            int lid = cands[i];
            if (basis.is_determined(sn.lin_bits[lid])) ++sr.n_red_emitted;
            else basis.add(sn.lin_bits[lid]);
            sr.gp.push_back(format_lineral(sn.lin_vars[lid], po[i] < 0.0f));
        }
        sr.rank_gain = static_cast<int>(basis.rank() - init_rank);
        auto t1 = std::chrono::steady_clock::now();
        sr.sim_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
        return sr;
    }

    std::vector<int> remaining = cands;
    double tot_pf = 0.0, tot_col = 0.0, tot_eq = 0.0;
    for (int step = 0; step < gp_len; ++step) {
        std::vector<int> fresh;
        fresh.reserve(remaining.size());
        for (int lid : remaining) {
            if (basis.is_determined(sn.lin_bits[lid])) ++sr.n_red_skipped;
            else fresh.push_back(lid);
        }
        remaining.swap(fresh);
        if (remaining.empty()) break;

        compute_feats(remaining, mat);
        int M = static_cast<int>(remaining.size());
        int best_i = 0;
        float best_s = score_tree.eval(&mat[0]);
        for (int i = 1; i < M; ++i) {
            float s = score_tree.eval(&mat[i * NUM_FEATS]);
            if (s > best_s) { best_s = s; best_i = i; }
        }
        float pol_v = pol_tree.eval(&mat[best_i * NUM_FEATS]);
        tot_pf += mat[best_i * NUM_FEATS + 5];
        tot_col += mat[best_i * NUM_FEATS + 9];
        tot_eq += mat[best_i * NUM_FEATS + 10];

        int lid = remaining[best_i];
        remaining.erase(remaining.begin() + best_i);
        if (!basis.add(sn.lin_bits[lid])) {
            ++sr.n_red_skipped;
            continue;
        }
        det_lin_cache.clear();
        det_var_cache.clear();
        if (sn.lin_vars[lid].size() >= 2) ++sr.n_multi;
        sr.gp.push_back(format_lineral(sn.lin_vars[lid], pol_v < 0.0f));
    }
    sr.exact_yield = tot_pf * 2.0 + tot_col + tot_eq * 0.5;
    sr.rank_gain = static_cast<int>(basis.rank() - init_rank);
    auto t1 = std::chrono::steady_clock::now();
    sr.sim_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    return sr;
}

std::string read_file(const std::string& p) {
    std::ifstream f(p);
    std::ostringstream ss;
    ss << f.rdbuf();
    return ss.str();
}

} // namespace

int main(int argc, char** argv) {
    if (argc < 5) {
        std::cerr << "Usage: lincascade_scorer <xnf_path> <genome_json> <gp_len> <pool_mode> [max_pool=80]\n";
        return 2;
    }
    std::string xnf_path = argv[1];
    std::string genome_path = argv[2];
    int gp_len = std::atoi(argv[3]);
    std::string pool_mode = argv[4];
    int max_pool = (argc >= 6) ? std::atoi(argv[5]) : 80;

    std::string gtxt = read_file(genome_path);
    JParser jp{gtxt, 0};
    JVal gj = jp.parse();
    const JVal* stj = gj.get("score_tree");
    const JVal* ptj = gj.get("pol_tree");
    if (!stj || !ptj) {
        std::cerr << "Invalid genome JSON: missing score_tree/pol_tree\n";
        return 3;
    }
    GPNode score_tree = GPNode::from_json(*stj);
    GPNode pol_tree = GPNode::from_json(*ptj);

    Snapshot sn = parse_xnf(xnf_path, 100, 60);
    SimResult sr = run_cascade(sn, score_tree, pol_tree, gp_len, pool_mode, max_pool);

    std::cout << "{\"gp\":[";
    for (size_t i = 0; i < sr.gp.size(); ++i) {
        if (i > 0) std::cout << ",";
        std::cout << "\"" << sr.gp[i] << "\"";
    }
    std::cout << "],\"parse_ms\":" << sn.parse_ms
              << ",\"sim_ms\":" << sr.sim_ms
              << ",\"total_ms\":" << (sn.parse_ms + sr.sim_ms)
              << ",\"n_multi\":" << sr.n_multi
              << ",\"n_red_skipped\":" << sr.n_red_skipped
              << ",\"n_red_emitted\":" << sr.n_red_emitted
              << ",\"redundancy_rate\":" << (sr.gp.empty() ? 0.0 : static_cast<double>(sr.n_red_emitted) / static_cast<double>(sr.gp.size()))
              << ",\"rank_gain\":" << sr.rank_gain
              << ",\"exact_yield\":" << sr.exact_yield
              << "}\n";
    return 0;
}
