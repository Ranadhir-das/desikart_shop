from django.core.management.base import BaseCommand

from store.evaluation import print_evaluation_report


class Command(BaseCommand):
    help = 'Benchmark all 5 DesiKart recommendation algorithms (Coverage, Diversity, Novelty, Latency).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--top-k',
            type=int,
            default=4,
            help='Number of recommendations to request per sample (default: 4).',
        )

    def handle(self, *args, **options):
        top_k = max(1, options['top_k'])
        print_evaluation_report(num_recommendations=top_k)
