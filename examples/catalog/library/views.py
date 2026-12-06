from django.http import HttpResponse


def welcome(request):
    return HttpResponse("Welcome")


def shelf(request, shelf):
    return HttpResponse(str(shelf))
