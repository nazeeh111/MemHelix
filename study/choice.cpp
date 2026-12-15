// Local, constrained letter scoring using the public llama.cpp C API.
// One line per question: option count, tab, UTF-8 single-line prompt.
// Only numeric results are emitted. Model parameters are never modified.
#include "llama.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <ctime>
#include <iomanip>
#include <iostream>
#include <sys/resource.h>
#include <string>
#include <vector>

static long long peak_bytes() {
    rusage data{};
    if (getrusage(RUSAGE_SELF, &data)) return -1;
#ifdef __APPLE__
    return data.ru_maxrss;
#else
    return 1024LL * data.ru_maxrss;
#endif
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    llama_backend_init();
    auto mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    auto *model = llama_model_load_from_file(argv[1], mp);
    if (!model) return 3;
    auto cp = llama_context_default_params();
    cp.n_ctx = 768;
    cp.n_batch = 768;
    cp.n_threads = 1;
    cp.n_threads_batch = 1;
    auto *ctx = llama_init_from_model(model, cp);
    if (!ctx) return 4;
    auto *vocab = llama_model_get_vocab(model);
    std::array<llama_token, 4> symbols{};
    for (size_t i = 0; i < symbols.size(); ++i) {
        char letter = static_cast<char>('A' + i);
        if (llama_tokenize(vocab, &letter, 1, &symbols[i], 1, false, false) != 1) return 5;
    }
    std::vector<llama_token> ids(cp.n_ctx);
    std::cout << "ready " << static_cast<double>(std::clock())/CLOCKS_PER_SEC << std::endl;
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.size() < 3 || line[1] != '\t' || line[0] < '2' || line[0] > '4') return 6;
        const int n = line[0] - '0';
        const auto start = std::chrono::steady_clock::now();
        const auto cpu = std::clock();
        const auto prompt = "<|im_start|>user\n" + line.substr(2) +
            " /no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n";
        int tokens = llama_tokenize(vocab, prompt.data(), static_cast<int>(prompt.size()),
                                    ids.data(), static_cast<int>(ids.size()), true, true);
        if (tokens <= 0 || static_cast<size_t>(tokens) > ids.size()) return 7;
        llama_memory_clear(llama_get_memory(ctx), true);
        auto batch = llama_batch_get_one(ids.data(), tokens);
        if (llama_decode(ctx, batch) != 0) return 8;
        const float *scores = llama_get_logits_ith(ctx, -1);
        if (!scores) return 9;
        int answer = 0;
        for (int i = 0; i < n; ++i) {
            if (!std::isfinite(scores[symbols[i]])) return 10;
            if (scores[symbols[i]] > scores[symbols[answer]]) answer = i;
        }
        auto elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now()-start);
        std::cout << answer << " " << tokens << " " << std::setprecision(10) << elapsed.count()
                  << " " << static_cast<double>(std::clock()-cpu)/CLOCKS_PER_SEC
                  << " " << peak_bytes() << std::endl;
    }
    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
    return 0;
}
