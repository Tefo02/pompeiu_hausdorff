/*
 * medir_rss.c - executa um comando e grava o pico exato de RSS do filho.
 *
 * uso: medir_rss SAIDA EXECUTAVEL [ARGS...]
 *
 * O pico vem de wait4() (ru_maxrss), mantido pelo kernel: não depende de
 * amostragem. O filho é criado por este processo pequeno (~1 MB), então o
 * piso da medida é o RSS do próprio wrapper, e não o do Python que o chamou.
 *
 * Se o processo estiver num cgroup v2 com controlador de memória (por exemplo
 * dentro de `systemd-run --user --scope -p MemoryMax=...`), também grava
 * oom_kill (memory.events) e memory.peak desse cgroup.
 *
 * SAIDA recebe linhas chave=valor. O código de saída é o do filho
 * (ou 128+sinal, se o filho foi morto por sinal).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static void ler_cgroup(FILE *out)
{
    char linha[4096], caminho[4200];
    FILE *f = fopen("/proc/self/cgroup", "r");
    if (!f)
        return;
    char *cg = NULL;
    while (fgets(linha, sizeof linha, f)) {
        if (strncmp(linha, "0::", 3) == 0) {
            cg = linha + 3;
            cg[strcspn(cg, "\n")] = 0;
            break;
        }
    }
    fclose(f);
    if (!cg)
        return;

    snprintf(caminho, sizeof caminho, "/sys/fs/cgroup%s/memory.events", cg);
    if ((f = fopen(caminho, "r"))) {
        char chave[64];
        long long v;
        while (fscanf(f, "%63s %lld", chave, &v) == 2)
            if (strcmp(chave, "oom_kill") == 0)
                fprintf(out, "cgroup_oom_kill=%lld\n", v);
        fclose(f);
    }
    snprintf(caminho, sizeof caminho, "/sys/fs/cgroup%s/memory.peak", cg);
    if ((f = fopen(caminho, "r"))) {
        long long v;
        if (fscanf(f, "%lld", &v) == 1)
            fprintf(out, "cgroup_peak_bytes=%lld\n", v);
        fclose(f);
    }
    snprintf(caminho, sizeof caminho, "/sys/fs/cgroup%s/memory.max", cg);
    if ((f = fopen(caminho, "r"))) {
        char v[64];
        if (fscanf(f, "%63s", v) == 1)
            fprintf(out, "cgroup_max=%s\n", v);
        fclose(f);
    }
}

int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr, "uso: %s SAIDA EXECUTAVEL [ARGS...]\n", argv[0]);
        return 2;
    }
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    pid_t p = fork();
    if (p < 0) {
        perror("fork");
        return 2;
    }
    if (p == 0) {
        execv(argv[2], argv + 2);
        perror("execv");
        _exit(127);
    }
    int st;
    struct rusage ru;
    while (wait4(p, &st, 0, &ru) < 0) {
        if (errno != EINTR) {
            perror("wait4");
            return 2;
        }
    }
    clock_gettime(CLOCK_MONOTONIC, &t1);

    FILE *out = fopen(argv[1], "w");
    if (!out) {
        perror(argv[1]);
        return 2;
    }
    fprintf(out, "maxrss_kb=%ld\n", ru.ru_maxrss);
    fprintf(out, "wall_ms=%.3f\n", (t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6);
    fprintf(out, "user_ms=%.3f\n", ru.ru_utime.tv_sec * 1e3 + ru.ru_utime.tv_usec / 1e3);
    int rc;
    if (WIFEXITED(st)) {
        rc = WEXITSTATUS(st);
        fprintf(out, "exit=%d\n", rc);
    } else {
        rc = 128 + WTERMSIG(st);
        fprintf(out, "signal=%d\n", WTERMSIG(st));
    }
    ler_cgroup(out);
    fclose(out);
    return rc;
}
