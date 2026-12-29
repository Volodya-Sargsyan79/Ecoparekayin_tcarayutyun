from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import render
from django.db import connection
from rest_framework.permissions import IsAuthenticated
from django.conf import settings
import os
import uuid
from PIL import Image
from io import BytesIO
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import JsonResponse
from .models import InformationForShift, ShiftDayInfo, LunchTime, Camera, UserAccess
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.dateparse import parse_datetime, parse_date
from .permissions import IsAdmin, IsAllUsers, IsForEmployee, IsForShiftAdd, IsForShiftInformationsAdd
from datetime import timedelta
from django.utils import timezone
from django.db.models import Sum

class GetMe(APIView):
    def get(self, request):
        user = request.user
        access = UserAccess.objects.filter(user=user).first()

        return Response({
            'id': user.id,
            'username': user.username,
            'groups': list(
                user.groups.values_list('name', flat=True)
            ),
            'region_id': access.region_id if access else None,
            'precinct_id': access.precinct_id if access else None,
        })

class GetRegionList(APIView):
    def get(self, request):
        try:
            cursor = connection.cursor()
            sql = '''
                SELECT
                    person_region.id,
                    person_region.region
                FROM person_region;
            '''
            cursor.execute(sql)
            columns = [col[0] for col in cursor.description]
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class GetPrecinctList(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        id = request.GET.get('id') or ''

        try:
            cursor = connection.cursor()
            sql = '''
                SELECT * FROM person_precinct
                WHERE person_precinct.region_id = %s;
            '''
            cursor.execute(sql, [id])
            columns = [col[0] for col in cursor.description]
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
   

class GetPositionList(APIView):
    def get(self, request):
        sql = '''
            SELECT * FROM person_position;
        '''

        try:
            cursor = connection.cursor()
            cursor.execute(sql)
            columns = [col[0] for col in cursor.description]  # <-- Get column names
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]
            
            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)       

class GetLastEmployee(APIView):
    permission_classes = [IsAuthenticated, IsAllUsers]
    def get(self, request):
        id = request.GET.get('id') or ''
        
        try:
            cursor = connection.cursor()

            sql = '''
                SELECT
                    person_employee.id,
                    person_employee.name,
                    person_employee.surname,
                    person_camera.number,
                    person_employee.phone,
                    person_employee.status
                FROM person_employee
                LEFT JOIN person_camera
                    ON person_employee.camera_id = person_camera.id
                WHERE person_employee.precinct_id = %s
            '''
            cursor.execute(sql, [id])
            columns = [col[0] for col in cursor.description]
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
class GetEmployee(APIView):
    permission_classes = [IsAuthenticated, IsForEmployee]
    def get(self, request, pk):
        try:
            cursor = connection.cursor()
            sql = '''
                SELECT * FROM ekopatrol.person_employee 
                JOIN person_region ON person_employee.region_id = person_region.id 
                JOIN person_precinct ON person_employee.precinct_id = person_precinct.id
                JOIN person_position ON person_employee.position_id = person_position.id 
                WHERE person_employee.id = %s;
            '''
            cursor.execute(sql, [pk])
            columns = [col[0] for col in cursor.description]
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GetLastCar(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        id = request.GET.get('id') or ''
        sql = '''
            SELECT *
            FROM person_car
            WHERE person_car.region_id = %s;
        '''

        try:
            cursor = connection.cursor()
            cursor.execute(sql, [id])
            columns = [col[0] for col in cursor.description]  # <-- Get column names
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            # Log the error using log_error function
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class GetLastRoute(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        id = request.GET.get('id') or ''

        try:
            cursor = connection.cursor()
            sql = '''
                SELECT id, route_number, route_length, registration_day, thumbnail
                FROM (
                    SELECT
                        person_route.id,
                        person_route.route_number,
                        person_route.route_length,
                        person_route.registration_day,
                        person_route.thumbnail,
                        ROW_NUMBER() OVER (
                            PARTITION BY person_route.route_number
                            ORDER BY person_route.registration_day DESC, person_route.id DESC
                        ) AS rn
                    FROM person_route
                    WHERE person_route.precinct_id = %s
                ) t
                WHERE rn = 1
                ORDER BY route_number;
            '''
            cursor.execute(sql, [id])
            columns = [col[0] for col in cursor.description]
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        

class GetRouteMap(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, pk):  # ✅ accept pk from URL
        try:
            cursor = connection.cursor()
            sql = '''
                SELECT person_route.id, route_number, route_length, image, kmz_file, region, precinct
                FROM person_route
                JOIN person_region ON person_route.region_id = person_region.id
                JOIN person_precinct ON person_route.precinct_id = person_precinct.id
                WHERE person_route.id = %s;
            '''
            cursor.execute(sql, [pk])  
            columns = [col[0] for col in cursor.description]
            row = cursor.fetchone() 

            if not row:
                return Response({'error': 'Route not found'}, status=status.HTTP_404_NOT_FOUND)

            result = dict(zip(columns, row))

            return Response(result, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class GetStationShiftList(APIView):
    permission_classes = [IsAuthenticated, IsAllUsers]
    def get(self, request):
        id = request.GET.get('id') or ''

        try:
            cursor = connection.cursor()
            sql = '''
                SELECT person_stationshift.id, person_stationshift.precinct_id, start_shift, end_shift, precinct,   car_number, board_number, route_number, route_length, thumbnail 
                FROM ekopatrol.person_stationshift 
                JOIN person_precinct ON person_stationshift.precinct_id = person_precinct.id 
                JOIN person_car ON person_stationshift.car_id = person_car.id
                JOIN person_route ON person_stationshift.route_id = person_route.id
                WHERE person_precinct.id = %s
                AND NOW() BETWEEN person_stationshift.start_shift
                AND person_stationshift.end_shift
            '''
            cursor.execute(sql, [id])

            columns = [col[0] for col in cursor.description]

            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        

class FilterStationShift(APIView):
    permission_classes = [IsAuthenticated, IsAllUsers]
    def get(self, request):
        id = request.GET.get('id')
        date_from = parse_date(request.GET.get('date_from') or '')
        date_to = parse_date(request.GET.get('date_to') or '') or date_from

        if not id or not date_from or not date_to:
            return Response(
                {'error': 'Տեղամասը և ամսաթվերը պարտադիր են'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            cursor = connection.cursor()
            sql = '''
                SELECT person_stationshift.id, start_shift, end_shift, precinct, car_number, board_number, route_number, route_length, thumbnail 
                FROM ekopatrol.person_stationshift 
                JOIN person_precinct ON person_stationshift.precinct_id = person_precinct.id 
                JOIN person_car ON person_stationshift.car_id = person_car.id
                JOIN person_route ON person_stationshift.route_id = person_route.id
                WHERE person_precinct.id = %s
                AND DATE(person_stationshift.start_shift) BETWEEN %s AND %s
            '''
            cursor.execute(sql, [id, date_from, date_to])
            columns = [col[0] for col in cursor.description]
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GetStationShift(APIView):
    permission_classes = [IsAuthenticated, IsAllUsers]
    def get(self, request, pk):
        try:
            cursor = connection.cursor()
            sql = '''
                SELECT 
                    person_stationshift.id, person_stationshift.start_shift, person_stationshift.end_shift, person_stationshift.route_id,
                    person_car.deviceId, person_car.car_number, person_car.board_number,
                    person_route.route_number, person_route.route_length, person_route.kmz_file,
                    person_region.region,
                    person_precinct.precinct,
                    -- Employee 1
                    e1.name AS employee_01_name, e1.surname AS employee_01_surname, 
                    e1.phone AS employee_01_phone, c1.number AS employee_01_camera,
                    p1.position_held AS employee_01_position_held,
                    -- Employee 2
                    e2.name AS employee_02_name, e2.surname AS employee_02_surname, 
                    e2.phone AS employee_02_phone, c2.number AS employee_02_camera,
                    p2.position_held AS employee_02_position_held,
                    -- Employee 3
                    e3.name AS employee_03_name, e3.surname AS employee_03_surname, 
                    e3.phone AS employee_03_phone, c3.number AS employee_03_camera,
                    p3.position_held AS employee_03_position_held,
                    -- Employee 4
                    e4.name AS employee_04_name, e4.surname AS employee_04_surname, 
                    e4.phone AS employee_04_phone, c4.number AS employee_04_camera,
                    p4.position_held AS employee_04_position_held
                FROM ekopatrol.person_stationshift
                JOIN person_car ON person_stationshift.car_id = person_car.id
                JOIN person_region ON person_stationshift.region_id = person_region.id
                JOIN person_precinct ON person_stationshift.precinct_id = person_precinct.id
                JOIN person_route ON person_stationshift.route_id = person_route.id
                LEFT JOIN person_employee e1 ON person_stationshift.employee_01_id = e1.id
                LEFT JOIN person_employee e2 ON person_stationshift.employee_02_id = e2.id
                LEFT JOIN person_employee e3 ON person_stationshift.employee_03_id = e3.id
                LEFT JOIN person_employee e4 ON person_stationshift.employee_04_id = e4.id
                LEFT JOIN person_position p1 ON e1.position_id = p1.id
                LEFT JOIN person_position p2 ON e2.position_id = p2.id
                LEFT JOIN person_position p3 ON e3.position_id = p3.id
                LEFT JOIN person_position p4 ON e4.position_id = p4.id
                LEFT JOIN person_camera c1 ON e1.camera_id = c1.id
                LEFT JOIN person_camera c2 ON e2.camera_id = c2.id
                LEFT JOIN person_camera c3 ON e3.camera_id = c3.id
                LEFT JOIN person_camera c4 ON e4.camera_id = c4.id
                WHERE person_stationshift.id = %s;
            '''
            cursor.execute(sql, [pk])
            columns = [col[0] for col in cursor.description]
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class AddStationShift(APIView):
    permission_classes = [IsAuthenticated, IsForShiftAdd]
    def post(self, request):
        start_shift = parse_datetime(request.data.get('start_shift'))
        end_shift = parse_datetime(request.data.get('end_shift'))
        car_id = request.data.get('car_id')
        employee_01_id = request.data.get('employee_01_id')
        employee_02_id = request.data.get('employee_02_id')
        employee_03_id = request.data.get('employee_03_id') or None
        employee_04_id = request.data.get('employee_04_id') or None
        region_id = request.data.get('region_id')
        precinct_id = request.data.get('precinct_id')
        route_id = request.data.get('route_id')

        try:
            with connection.cursor() as cursor:

                cursor.execute('''
                    SELECT COUNT(*) FROM person_stationshift
                    WHERE start_shift = %s AND car_id = %s
                ''', [start_shift, car_id])
                exists = cursor.fetchone()[0]

                if exists:
                    return Response(
                        {"error": "Այս start_shift և car_id-ով գրառում արդեն գոյություն ունի"},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                cursor.execute('''
                    INSERT INTO person_stationshift 
                    (
                        start_shift, end_shift,
                        employee_01_id, employee_02_id,
                        employee_03_id, employee_04_id,
                        region_id, precinct_id,
                        car_id, route_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ''', [
                    start_shift,
                    end_shift,
                    employee_01_id,
                    employee_02_id,
                    employee_03_id,
                    employee_04_id,
                    region_id,
                    precinct_id,
                    car_id,
                    route_id
                ])

            return Response({"message": "success"}, status=201)

        except Exception as e:
            return Response({'error': str(e)}, status=500)
        


def create_thumbnail(image, thumb_name):
    img = Image.open(image)
    img = img.convert('RGB')
    img.thumbnail((300, 200))
    thumb_io = BytesIO()
    img.save(thumb_io, 'JPEG', quality=85)
    thumb_path = default_storage.save(
        f'map/{thumb_name}',
        ContentFile(thumb_io.getvalue())
    )

    return thumb_path

class AddRoute(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]
    def post(self, request):
        try:
            # 🔹 form data
            region_id = int(request.data.get('region_id'))
            precinct_id = int(request.data.get('precinct_id'))
            route_number = request.data.get('route_number')
            route_length = int(request.data.get('route_length'))

            image = request.FILES.get('image')

            file_path = None
            thumbnail_path = None

            if image:
                name, ext = os.path.splitext(image.name)
                unique_id = uuid.uuid4().hex[:6]
                file_name = f"{name}-{unique_id}{ext}"
                file_path = default_storage.save(f'{file_name}', image)
                image.seek(0)
                thumb_name = f"{name}-{unique_id}_thumb.jpg"
                thumbnail_path = create_thumbnail(image, thumb_name)

            sql = '''
                INSERT INTO person_route 
                (region_id, precinct_id, route_number, route_length, image, thumbnail)
                VALUES (%s, %s, %s, %s, %s, %s)
            '''

            with connection.cursor() as cursor:
                cursor.execute(sql, [
                    region_id,
                    precinct_id,
                    route_number,
                    route_length,
                    file_path,
                    thumbnail_path
                ])

            return Response({
                "message": "Route created",
                "image": file_path,
                "thumbnail": thumbnail_path
            }, status=201)

        except Exception as e:
            import traceback
            traceback.print_exc()
            return Response({'error': str(e)}, status=500)

        
class AddInformationForShift(APIView):
    permission_classes = [IsAuthenticated, IsForShiftInformationsAdd]
    def post(self, request):
        text_info = request.data.get('text')
        shift_id = request.data.get('shift')
        pdf_file = request.FILES.get('PDF')

        try:
            instance = InformationForShift(
                text_info=text_info,
                shift_id=shift_id
            )
            
            if pdf_file:
                instance.pdf_file = pdf_file  # Django-ն ինքը կպահի pdf/ թղթապանակում
            
            instance.save()

            return Response({
                "message": "Info for shift added successfully",
                "pdf_file": instance.pdf_file.url if instance.pdf_file else None,
            }, status=status.HTTP_201_CREATED)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
class GetInformationForShift(APIView):
    permission_classes = [IsAuthenticated, IsAllUsers]
    def get(self, request):
        id = request.GET.get('id')

        try:
            cursor = connection.cursor()
            sql = '''
                SELECT * FROM ekopatrol.person_informationforshift 
                WHERE person_informationforshift.shift_id = %s;
            '''
            cursor.execute(sql, [id])
            columns = [col[0] for col in cursor.description]
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        

class AddShiftDayInfo(APIView):
    permission_classes = [IsAuthenticated, IsForShiftInformationsAdd]
    def post(self, request):
        precinct_id = request.data.get('precinct')
        registration_day = request.data.get('registration_day')
        pdf_file = request.FILES.get('PDF')

        try:
            parsed_registration_day = parse_date(registration_day) if registration_day else None
            if registration_day and not parsed_registration_day:
                return Response(
                    {'error': 'Ամսաթվի ձևաչափը սխալ է'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            instance = ShiftDayInfo(
                precinct_id=precinct_id
            )

            if pdf_file:
                instance.pdf_file = pdf_file
            
            instance.save()

            if parsed_registration_day:
                instance.registration_day = parsed_registration_day
                instance.save(update_fields=['registration_day'])
            
            return Response({
                "message": "Info for shift added successfully",
                "pdf_file": instance.pdf_file.url if instance.pdf_file else None,
            }, status=status.HTTP_201_CREATED)
        
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
class GetShiftDayInfo(APIView):
    permission_classes = [IsAuthenticated, IsAllUsers]
    def get(self, request):
        id = request.GET.get('id')
        date = request.GET.get('date')

        try:
            cursor = connection.cursor()
            sql = '''
                SELECT * FROM person_shiftdayinfo
                WHERE person_shiftdayinfo.precinct_id = %s
            '''
            params = [id]
            if date:
                sql += ' AND person_shiftdayinfo.registration_day = %s'
                params.append(date)
            else:
                sql += ' AND person_shiftdayinfo.registration_day = CURRENT_DATE'
            cursor.execute(sql, params)
            columns = [col[0] for col in cursor.description]
            results = [
                dict(zip(columns, row)) for row in cursor.fetchall()
            ]

            return Response(results, status=status.HTTP_200_OK)
        
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@csrf_exempt
def start_lunch(request):
    if request.method != "POST":
        return JsonResponse(
            {"error": "POST required"},
            status=405,
        )

    shift_id = request.POST.get("shift_id")

    if not shift_id:
        return JsonResponse(
            {"error": "shift_id չկա"},
            status=400,
        )

    # Միաժամանակ երկու ակտիվ ընդմիջում չի թույլատրվում
    active_lunch = LunchTime.objects.filter(
        shift_id=shift_id,
        end_lanch__isnull=True,
    ).first()

    if active_lunch:
        return JsonResponse(
            {
                "error": "Ընդմիջումն արդեն սկսված է",
                "id": active_lunch.id,
            },
            status=400,
        )

    total_limit = settings.LUNCH_TOTAL_LIMIT_MINUTES

    # Հաշվում ենք այս հերթափոխում արդեն օգտագործված ընդհանուր րոպեները
    used_minutes = (
        LunchTime.objects.filter(
            shift_id=shift_id,
            end_lanch__isnull=False,
        ).aggregate(
            total=Sum("duration")
        )["total"]
        or 0
    )

    remaining_minutes = total_limit - used_minutes

    # Եթե ամբողջ սահմանաչափն արդեն օգտագործվել է
    if remaining_minutes <= 0:
        return JsonResponse(
            {
                "error": "Ընդմիջման ամբողջ ժամանակն արդեն օգտագործվել է",
                "total_limit": total_limit,
                "used_minutes": used_minutes,
                "remaining_minutes": 0,
            },
            status=400,
        )

    current_datetime = timezone.localtime()

    # Ավտոմատ ավարտը դրվում է միայն մնացած ժամանակով
    auto_end_datetime = (
        current_datetime
        + timedelta(minutes=remaining_minutes)
    )

    lunch = LunchTime.objects.create(
        shift_id=shift_id,
        start_lanch=current_datetime.time().replace(
            microsecond=0
        ),
        auto_end_at=auto_end_datetime,
    )

    return JsonResponse(
        {
            "ok": True,
            "id": lunch.id,
            "start": lunch.start_lanch.strftime("%H:%M:%S"),
            "auto_end_at": timezone.localtime(
                lunch.auto_end_at
            ).strftime("%Y-%m-%d %H:%M:%S"),
            "total_limit": total_limit,
            "used_minutes": used_minutes,
            "remaining_minutes": remaining_minutes,
            "duration": None,
        }
    )

@csrf_exempt
def end_lunch(request):
    if request.method != "POST":
        return JsonResponse(
            {"error": "POST required"},
            status=405,
        )

    shift_id = request.POST.get("shift_id")

    if not shift_id:
        return JsonResponse(
            {"error": "shift_id չկա"},
            status=400,
        )

    lunch = (
        LunchTime.objects.filter(
            shift_id=shift_id,
            end_lanch__isnull=True,
        )
        .order_by("-id")
        .first()
    )

    if not lunch:
        return JsonResponse(
            {"error": "Չավարտված ընդմիջում չի գտնվել"},
            status=404,
        )

    current_datetime = timezone.now()

    if (
        lunch.auto_end_at
        and current_datetime >= lunch.auto_end_at
    ):
        end_datetime = timezone.localtime(lunch.auto_end_at)
        lunch.ended_automatically = True
    else:
        end_datetime = timezone.localtime(current_datetime)
        lunch.ended_automatically = False

    lunch.end_lanch = end_datetime.time().replace(microsecond=0)
    lunch.save()

    return JsonResponse(
        {
            "ok": True,
            "id": lunch.id,
            "start": lunch.start_lanch.strftime("%H:%M:%S"),
            "end": lunch.end_lanch.strftime("%H:%M:%S"),
            "duration": lunch.duration_display,
            "ended_automatically": lunch.ended_automatically,
        }
    )


def get_lunches(request):
    shift_id = request.GET.get("shift_id")
    lunches = LunchTime.objects.filter(
        shift_id=shift_id,
    ).order_by("id")
    data = []

    for lunch in lunches:
        # Եթե ընդմիջումն ավարտված չէ՝ duration-ը null
        if lunch.end_lanch is None:
            formatted_duration = None
        else:
            total_minutes = lunch.duration or 0
            hours, minutes = divmod(total_minutes, 60)
            formatted_duration = f"{hours:02d}:{minutes:02d}"

        data.append(
            {
                "id": lunch.id,
                "start": (
                    lunch.start_lanch.strftime("%H:%M:%S")
                    if lunch.start_lanch
                    else None
                ),
                "end": (
                    lunch.end_lanch.strftime("%H:%M:%S")
                    if lunch.end_lanch
                    else None
                ),
                "duration": formatted_duration,
            }
        )

    return JsonResponse(data, safe=False)