/* Analizador mínimo de opciones para compilar Antiword en Windows; escrito para ArchaeoHub. */
#include <stdio.h>
#include <string.h>
int optind = 1;
int opterr = 1;
int optopt = 0;
char *optarg = NULL;
int getopt(int argc, char **argv, const char *options) {
    static const char *next = NULL;
    const char *found;
    char option;
    optarg = NULL;
    if (!next || !*next) {
        if (optind >= argc || argv[optind][0] != '-' || !argv[optind][1]) return -1;
        if (!strcmp(argv[optind], "--")) { ++optind; return -1; }
        next = argv[optind++] + 1;
    }
    option = *next++;
    optopt = option;
    found = strchr(options, option);
    if (!found || option == ':') return '?';
    if (found[1] == ':') {
        if (*next) { optarg = (char *) next; next = NULL; }
        else if (optind < argc) { optarg = argv[optind++]; next = NULL; }
        else return options[0] == ':' ? ':' : '?';
    }
    return (unsigned char) option;
}
#include <windows.h>
/* Conserva la página de códigos del sistema; la conversión se solicita expresamente en UTF-8. */
int iGetCodepage(void) { return (int) GetACP(); }
