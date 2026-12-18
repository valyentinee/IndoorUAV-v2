#include "IndoorGameInstance.h"
#include "CollisionQueryParams.h"
#include "CollisionShape.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonSerializer.h"

// One synchronous client per game process. Query the trajectory before SetPose:
// the final pose alone cannot tell us whether the motion crossed an obstacle.
void UIndoorGameInstance::PollCollision(UStaticMeshComponent* Body)
{
    const FString Dir = FPaths::ProjectSavedDir() / TEXT("IndoorQueries");
    const FString Request = Dir / TEXT("request.json");
    if (!Body->GetStaticMesh() || !FPaths::FileExists(Request)) return;
    FString Text;
    if (!FFileHelper::LoadFileToString(Text, *Request)) return;
    TSharedPtr<FJsonObject> Job;
    if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Job) || !Job) return;
    FString Id;
    if (!Job->TryGetStringField(TEXT("id"), Id) || Id.IsEmpty() || Id == LastQuery) return;

    // Each endpoint is [x_cm, y_cm, z_cm, qx, qy, qz, qw] in UE axes.
    auto ReadPose = [&](const TCHAR* Key, FVector& P, FQuat& Q)
    {
        const TArray<TSharedPtr<FJsonValue>>* Values = nullptr;
        if (!Job->TryGetArrayField(Key, Values) || Values->Num() != 7) return false;
        double V[7];
        for (int I = 0; I < 7; ++I)
            if (!(*Values)[I]->TryGetNumber(V[I]) || !FMath::IsFinite(V[I])) return false;
        P = FVector(V[0], V[1], V[2]);
        Q = FQuat(V[3], V[4], V[5], V[6]);
        return Q.IsNormalized();
    };
    FVector A, B;
    FQuat QA, QB;
    if (!ReadPose(TEXT("start"), A, QA) || !ReadPose(TEXT("end"), B, QB)) return;
    const double Span = FMath::Max(FVector::Distance(A, B),
                                   FMath::RadiansToDegrees(QA.AngularDistance(QB)));
    if (Span > 4096.0) return; // bound the work for one step; checked by the client too
    const int32 N = FMath::Max(1, FMath::CeilToInt32(Span)); // <= 1 cm and 1 degree
    const FVector Half = Body->GetStaticMesh()->GetBounds().BoxExtent *
                         Body->GetComponentScale().GetAbs();
    const FCollisionShape Exact = FCollisionShape::MakeBox(Half);
    // Extra 1.5 mm per side accounts for rotation during each short sweep.
    const FCollisionShape Padded = FCollisionShape::MakeBox(Half + FVector(0.15));
    FCollisionQueryParams Params(SCENE_QUERY_STAT(IndoorCollision), false);
    Params.AddIgnoredActor(Body->GetOwner());
    Params.bFindInitialOverlaps = true;
    const ECollisionChannel Channel = Body->GetCollisionObjectType();
    bool Hit = false;
    for (int32 I = 0; I <= N && !Hit; ++I)
    {
        const double T = double(I) / N;
        const FVector P = FMath::Lerp(A, B, T);
        Hit = GetWorld()->OverlapBlockingTestByChannel(
            P, FQuat::Slerp(QA, QB, T), Channel, Exact, Params);
        if (!Hit && I < N)
        {
            Hit = GetWorld()->SweepTestByChannel(P, FMath::Lerp(A, B, double(I+1)/N),
                FQuat::Slerp(QA, QB, (I+0.5)/N), Channel, Padded, Params);
        }
    }
    const FString Reply = Dir / TEXT("reply.json");
    const FString Temp = Reply + TEXT(".part");
    TSharedRef<FJsonObject> Result = MakeShared<FJsonObject>();
    Result->SetStringField(TEXT("id"), Id);
    Result->SetBoolField(TEXT("collision"), Hit);
    FString Data;
    if (FJsonSerializer::Serialize(Result, TJsonWriterFactory<>::Create(&Data)) &&
        FFileHelper::SaveStringToFile(Data, *Temp, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM) &&
        IFileManager::Get().Move(*Reply, *Temp, true))
    {
        LastQuery = Id;
    }
}
