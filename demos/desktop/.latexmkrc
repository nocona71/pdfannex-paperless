$pdf_mode = 1;
$out_dir = '.';
$aux_dir = '.';
$silent = 1;

my $integration = `kpsewhich --format=texmfscripts pdfannex_latexmkrc`;
die "Cannot find pdfannex latexmk integration\n" if $? != 0;
chomp $integration;
die "Cannot find pdfannex latexmk integration\n" unless length $integration;
my $loaded = do $integration;
die "Cannot load pdfannex latexmk integration: $@ $!\n" if $@ || !defined $loaded;
