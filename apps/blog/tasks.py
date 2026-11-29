from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404

from apps.blog.models import Comment


@shared_task
def send_new_comment_email(comment_id: int) -> None:
    comment = get_object_or_404(
        Comment.objects.select_related(
            "post",
            "post__author",
            "author",
        ),
        pk=comment_id,
    )

    post = comment.post
    recipient = post.author

    if comment.author_id == recipient.id:
        return

    author_name = (
        f"{comment.author.first_name} "
        f"{comment.author.last_name}"
    ).strip()

    send_mail(
        subject=f'New comment on "{post.title}"',
        message=(
            f"New comment from {author_name}:\n\n"
            f"{comment.body}"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[recipient.email],
        fail_silently=False,
    )