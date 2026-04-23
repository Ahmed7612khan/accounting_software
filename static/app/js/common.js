
$(document).ready(function() {

    
        $('fieldset:nth-child(1) select').select2()
        $('#changelist-filter select').select2()
        // $("#id_user").select2()
        
        setTimeout(function(){
            
            $("#id_user_permissions_from").select2('destroy');  
            // $("#id_user_permissions_to").select2('destroy'); 

            $("#id_groups_from").select2('destroy');  
            $("#id_permissions_from").select2('destroy');  
            $("#id_permissions_to").select2('destroy');  

            
            // $("#id_groups_to").select2('destroy'); 
            
            
        },1000)
     

        document.querySelectorAll('input[type="number"]').forEach(function(input){
        input.addEventListener("blur", function(){
                if(this.value.trim() === ""){
                    this.value = 0;
                }
            });
        });

        

        
    

});

function ShowToast(type , title , msg){

    if (type == 'success'){
        var icon = '<img src="/static/app/img/icon_success.png" />'
    }
    else if (type == 'warning'){
        var icon = '<img src="/static/app/img/icon_warning.png" />'
    }
    else if (type == 'error'){
        var icon = '<img src="/static/app/img/icon_error.png" />'
    }
    else if (type == 'info'){
        var icon = '<img src="/static/app/img/icon_info.png" />'
    }

    notify({
        type: type, //alert | success | error | warning | info
        title: title,
        message: msg,
        position: {
            x: "right", //right | left | center
            y: "top" //top | bottom | center
        },
        icon: icon, //<i>
        size: "normal", //normal | full | small
        overlay: false, //true | false
        closeBtn: true, //true | false
        overflowHide: false, //true | false
        spacing: 20, //number px
        theme: "default", //default | dark-theme
        autoHide: true, //true | false
        delay: 3000, //number ms
        onShow: null, //function
        onClick: null, //function
        onHide: null, //function
        template: '<div class="notify"><div class="notify-text"></div></div>'
    });
}






